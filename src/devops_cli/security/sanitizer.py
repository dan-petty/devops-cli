"""Universal secret masking, credential redaction, and token sanitization engine.

The userinfo of a URL is masked, whatever the scheme (#2662). A URL parser finds it, never a
pattern: `urllib.parse.urlsplit` in free text (`redact_text`) and `httpx2.URL` in a single URL
(`mask_uri_credentials`).

- A user name and a password: `redact_text` shows `<masked-user>:<masked-password>`.
  `mask_uri_credentials` keeps the user name and shows `user:***`.
- A password with no user name: `redact_text` shows `<masked-user>:<masked-password>`, and
  `mask_uri_credentials` shows `***`.
- A user name with no password: the user name is masked, as `<masked-user>` in `redact_text` and as
  `***` in `mask_uri_credentials`. A service can take a token as the user name, with an empty
  password (httpx2 sends such a URL as Basic authentication). A token and a harmless name such as
  `git` in `ssh://git@host/` look the same to a parser, so the rule masks both. pip masks a user
  name with no password in the same way.
- A URL with no userinfo stays as written in `redact_text`. An `@` after the authority, as in a
  query, is not userinfo. `mask_uri_credentials` fails closed for a text that has an `@` and no
  userinfo, and returns `<masked-url>` (#1109).

A user name with a `/`, `?` or `#` that is not percent-encoded is not valid userinfo. The parser
reads it as part of the host or the path, so the rule cannot mask it.
"""

from __future__ import annotations

import ipaddress
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final, Literal
from urllib.parse import urlsplit

import httpx2

from devops_cli.config.constants import (
    CONST_MCP_SECRET_PARAMETER_WORDS,
    CONST_REDACTED_LOG_VALUE,
    CONST_URL_CANDIDATE_RE,
)
from devops_cli.core.validation import is_loopback_host

# The keyword patterns below match a word following "secret", "token" or "password". In
# prose that word is usually English: "unify secret resolution" was rewritten to "unify
# <masked-token>", and that corruption reached published release descriptions before anyone
# noticed, because the changelog is masked on its way out. A credential is distinguishable
# from a word -- it carries a digit, a capital, or a separator, or it is longer than any
# English word -- so the value is inspected rather than assumed.
_CREDENTIAL_MIN_OPAQUE_LENGTH = 24
# What a URL shows in place of its masked userinfo.
_URL_MASK = "***"


def _looks_like_a_credential(value: str) -> bool:
    """Report whether a value following a credential keyword is plausibly a secret.

    Treating any uppercase letter as a credential signal was wrong: an ordinary word is
    capitalised at the start of a sentence or in a heading. "Secret Resolution" and "Token
    Governance" were rewritten to "Secret <masked-token>" and "Token <masked-token>" in the
    published v0.2.22 release description for exactly that reason, because the first fix
    for this was tested only against lowercase prose.

    A leading capital marks a word. An internal capital, a digit, a separator, or a length
    no English word reaches marks a token.
    """
    if len(value) >= _CREDENTIAL_MIN_OPAQUE_LENGTH:
        return True
    if any(char.isdigit() or char in "_-." for char in value):
        return True
    return any(char.isupper() for char in value[1:])


def _has_a_token_shape(value: str) -> bool:
    """Whether a value after a space-separated keyword reads as a token, not a name (#5240).

    A name such as `devops-cli` after "Secret", or `revoke-self` after "token", carries only
    lower-case words and hyphens. A token carries a digit, an internal capital, or a length no
    English word reaches. The assignment forms keep the wider rule of `_mask_literal`.
    """
    if len(value) >= _CREDENTIAL_MIN_OPAQUE_LENGTH:
        return True
    if any(char.isdigit() or char == "." for char in value):
        return True
    return any(char.isupper() for char in value[1:])


def _mask_credential_like_value(match: re.Match[str]) -> str:
    """Replace a keyword-prefixed value only when it looks like a credential."""
    value = match.group(1)
    if not _looks_like_a_credential(value) or not _has_a_token_shape(value):
        return match.group(0)
    return match.group(0).replace(value, "<masked-token>")


def _mask_url_candidate(match: re.Match[str]) -> str:
    """Redact embedded credentials from candidate URL found in free text."""
    candidate = match.group(0)
    has_at = "@" in candidate
    try:
        parts = urlsplit(candidate)
    except Exception:  # noqa: BLE001
        return "<masked-url>" if has_at else candidate

    # The userinfo starts right after "://" and the parser gives its parts as written.
    userinfo_start = candidate.find("://") + 3
    if parts.password is not None:
        userinfo_len = len(parts.username or "") + 1 + len(parts.password)
        return (
            f"{candidate[:userinfo_start]}"
            f"<masked-user>:<masked-password>"
            f"{candidate[userinfo_start + userinfo_len :]}"
        )
    if parts.username:
        return (
            f"{candidate[:userinfo_start]}"
            f"<masked-user>"
            f"{candidate[userinfo_start + len(parts.username) :]}"
        )

    if has_at:
        try:
            _ = parts.port
        except ValueError:
            return "<masked-url>"

    return candidate


# A replacement is a literal for a pattern whose whole match is the secret, or a
# callable where the match also covers surrounding text that must survive.
_Replacement = str | Callable[[re.Match[str]], str]


def _handle_closing_bracket(
    ch: str,
    stack: list[str],
    pairs: dict[str, str],
    rest: str,
    idx: int,
) -> bool | None:
    """Process a closing bracket; returns True/False if chain finished/invalid, or None to continue."""
    if not stack or stack[-1] != pairs[ch]:
        return False
    stack.pop()
    if stack:
        return None
    tail = rest[idx + 1 :]
    return not tail or _is_code_chain_tail(tail)


def _is_valid_bracket_chain(rest: str) -> bool:
    """Validate that brackets in code expression are balanced and followed only by attribute or call chains."""
    stack: list[str] = []
    pairs = {")": "(", "]": "["}
    for i, ch in enumerate(rest):
        if ch in ("(", "["):
            stack.append(ch)
        elif ch in pairs:
            res = _handle_closing_bracket(ch, stack, pairs, rest, i)
            if res is not None:
                return res
    return False


def _is_valid_segment(seg: str) -> bool:
    """Check if an expression segment is an identifier or valid call/index."""
    if not seg:
        return False
    for delimiter in ("(", "["):
        if delimiter in seg:
            idx = seg.find(delimiter)
            return seg[:idx].isidentifier() and _is_valid_bracket_chain(seg[idx:])
    return seg.isidentifier()


def _is_code_chain_tail(tail: str) -> bool:
    """Verify that a chain tail starting with '.' is composed of identifiers or calls."""
    if not tail.startswith("."):
        return False
    segments = tail[1:].split(".")
    return all(_is_valid_segment(seg) for seg in segments)


def _is_code_call_or_index(val: str) -> bool:
    """Check if value is a dotted identifier path followed by a call or index expression."""
    idx_paren = val.find("(")
    idx_bracket = val.find("[")
    indices = [i for i in (idx_paren, idx_bracket) if i != -1]
    if not indices:
        return False
    first_bracket_idx = min(indices)
    if first_bracket_idx <= 0:
        return False

    prefix = val[:first_bracket_idx]
    if not all(p.isidentifier() for p in prefix.split(".")):
        return False

    rest = val[first_bracket_idx:]
    if rest in ("(", "["):
        return True
    return _is_valid_bracket_chain(rest)


def _is_code_value(value: str) -> bool:
    """Check if value is shaped like an unquoted code expression rather than a credential."""
    val = value.strip()
    if not val:
        return False
    parts = val.split(".")
    if len(parts) >= 2 and all(p.isidentifier() for p in parts):
        return True
    return _is_code_call_or_index(val)


def _mask_literal(match: re.Match[str], masked: str, is_code: bool = False) -> str:
    """Mask an assigned credential, leaving an unquoted code expression as written.

    Rewriting code before review hides defects: an MD5-hashed password or a token read from
    the query string turn into what look like harmless redactions.

    A colon is also prose punctuation. buildx writes "failed to fetch oauth token: unexpected
    status from GET ...". The rule rewrote the word "unexpected", so the printed error did not
    say what failed. After a colon, an unquoted value that reads as a word stays as written.

    An equals sign states an assignment, and so does a quote mark. Such a value stays masked
    whatever it looks like, because a password can be a plain word. The value of `token:=word`
    starts with an equals sign, so it stays masked too.
    """
    value = match.group("value")
    quote = match.group("quote")
    if is_code and not quote and _is_code_value(value):
        return match.group(0)
    is_prose = (
        match.group("sep") == ":"
        and not quote
        and not value.startswith("=")
        and not _looks_like_a_credential(value.rstrip("."))
    )
    if is_prose:
        return match.group(0)
    return masked


# One character of an assigned value. A backslash that starts an escaped quote mark, `\"` or `\'`,
# ends the value. JSON text writes a quote mark inside a string in that way. A mask of the
# backslash alone leaves a quote mark that ends the string early (#2569). A double backslash is one
# character, so a value never splits it.
_VALUE_CHAR = r"""(?:[^\s\"',;\\]|\\\\|\\(?![\\\"']))"""


def _quoted(value: str) -> str:
    """Wrap the pattern of an assigned value in an optional pair of quote marks.

    The pair is the group `quote` and a closing quote mark of the same kind. A match with no
    opening quote mark has no closing one. A value such as the token in
    `"download_url":"https://example.com/f?token=<value>"` ends inside a string. The quote mark
    after it closes that string, and a mask that takes that mark breaks the JSON text (#2569).
    After an opening quote mark, the closing one stays optional, so a value with no closing mark
    is masked.
    """
    return r"""(?P<quote>["'])?""" + value + r"(?(quote)(?P=quote)?)"


def _build_secret_patterns(is_code: bool) -> tuple[tuple[re.Pattern[str], _Replacement], ...]:
    # A keyword and its value sit on one line. Between them, and in a check after the value,
    # a pattern allows whitespace other than a line break, `[^\S\r\n]`, and never `\s`: with
    # `\s`, a line that ends with a keyword took the first word of the next line as its value,
    # and a `(` at the start of the next line unmasked the value as if it were a call.
    return (
        (
            # GitHub documents six token prefixes; the only length it states is the legacy
            # 40-character installation token, so a ghs_ body has at least 36 characters. ghp_,
            # gho_, ghu_ and ghr_ keep a 10-character minimum, so a shortened token is still
            # masked, and github_pat_ keeps 20. Installation tokens (Actions' GITHUB_TOKEN
            # included) are now ghs_APPID_JWT, about 520 characters and varying, so ghs_ also
            # allows "." and "-". A prefix after a letter, a digit or "_" is inside a longer word,
            # such as the identifier "test_it_reads_ghu_login_of_the_user", and is left alone.
            re.compile(
                r"(?<![A-Za-z0-9_])(?:gh[pour]_[A-Za-z0-9_]{10,}|ghs_[A-Za-z0-9_.-]{36,}"
                r"|github_pat_[A-Za-z0-9_]{20,})\b"
            ),
            "<masked-github-token>",
        ),
        (
            re.compile(
                r"\b(?:password|passwd|pwd)[^\S\r\n]*(?P<sep>[:=])[^\S\r\n]*"
                + _quoted(rf"(?!<masked-)(?P<value>{_VALUE_CHAR}{{8,}})"),
                re.IGNORECASE,
            ),
            lambda match: _mask_literal(match, "password=<masked-password>", is_code=is_code),
        ),
        (
            re.compile(
                r"(?<![a-zA-Z0-9/\\])(?<!task-)(?<!subtask-)sk-ant-[A-Za-z0-9_-]{19,}[A-Za-z0-9]\b"
            ),
            "<masked-anthropic-key>",
        ),
        (
            re.compile(
                r"(?<![a-zA-Z0-9/\\])(?<!task-)(?<!subtask-)sk-(?!ant-)[A-Za-z0-9_-]{19,}[A-Za-z0-9]\b"
            ),
            "<masked-openai-key>",
        ),
        (re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "<masked-aws-key-id>"),
        (
            re.compile(
                r"\b(?:token|auth_token)[^\S\r\n]*(?P<sep>[:=])[^\S\r\n]*"
                + _quoted(rf"(?!<masked-)(?P<value>{_VALUE_CHAR}{{8,}})"),
                re.IGNORECASE,
            ),
            lambda match: _mask_literal(match, "token=<masked-token>", is_code=is_code),
        ),
        (
            re.compile(
                r"(?:aws_secret_access_key|AWS_SECRET_ACCESS_KEY)[^\S\r\n]*[:=][^\S\r\n]*"
                + _quoted(r"[A-Za-z0-9/+=]{40}")
            ),
            "aws_secret_access_key=<masked-aws-secret>",
        ),
        (
            re.compile(
                r"(?:client_secret|client-secret|AZURE_CLIENT_SECRET)[^\S\r\n]*[:=][^\S\r\n]*"
                + _quoted(r"[A-Za-z0-9_\-~.]{20,}")
            ),
            "client_secret=<masked-client-secret>",
        ),
        (
            re.compile(
                r"\b(?:gcloud[- ]?auth[- ]?token|google[-\s]?service[-\s]?account|gcp_[A-Za-z0-9_]{20,})"
            ),
            "<masked-gcp-service-account>",
        ),
        (
            re.compile(
                r"\b(?:api[_-]?key|access[_-]?token|bearer[_-]?token|auth[_-]?token)"
                r"[^\S\r\n]*[:=][^\S\r\n]*"
                r"(?:[\"'][A-Za-z0-9_\-.]{16,}[\"']|(?![\"'])[A-Za-z0-9_\-.]{20,}\b"
                r"(?![^\S\r\n]*\())",
                re.IGNORECASE,
            ),
            "api_key=<masked-api-key>",
        ),
        (
            re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
            "<masked-jwt>",
        ),
        (
            re.compile(
                r"((?:[:=][^\S\r\n]*[\"']?|\bBearer[^\S\r\n]+|\btoken[^\S\r\n]+|[\"']))"
                r"secret_[A-Za-z0-9_]{10,}\b",
                re.IGNORECASE,
            ),
            r"\g<1><masked-secret>",
        ),
        (
            re.compile(
                r"\b(?:token|bearer|secret|password|api_key)[^\S\r\n]+([A-Za-z0-9_\-.]{10,})\b",
                re.IGNORECASE,
            ),
            _mask_credential_like_value,
        ),
        (
            re.compile(
                r"-----BEGIN (?:[A-Z0-9_-]+\s+)?PRIVATE KEY-----"
                r"[\s\S]+?-----END (?:[A-Z0-9_-]+\s+)?PRIVATE KEY-----"
            ),
            # Keep the key's line count, so line numbers after it still match the file.
            lambda match: "<masked-private-key>" + "\n" * match.group(0).count("\n"),
        ),
        (
            CONST_URL_CANDIDATE_RE,
            _mask_url_candidate,
        ),
        (
            re.compile(
                r"\b(?:hvs\.[A-Za-z0-9_-]{20,}|s\.[A-Za-z0-9]{24}|hvb\.[A-Za-z0-9_-]{20,})\b"
            ),
            "<masked-vault-token>",
        ),
        (
            re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}\b"),
            "<masked-gitlab-token>",
        ),
        (
            re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+"),
            "<masked-slack-webhook>",
        ),
        (
            re.compile(r"\bhf_[A-Za-z0-9]{32,}\b"),
            "<masked-huggingface-token>",
        ),
    )


_SECRET_PATTERNS_DATA: tuple[tuple[re.Pattern[str], _Replacement], ...] = _build_secret_patterns(
    is_code=False
)
_SECRET_PATTERNS_CODE: tuple[tuple[re.Pattern[str], _Replacement], ...] = _build_secret_patterns(
    is_code=True
)
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], _Replacement], ...] = _SECRET_PATTERNS_DATA

_CODE_LANGUAGES: frozenset[str] = frozenset(
    {
        "bash",
        "c",
        "cpp",
        "csharp",
        "go",
        "java",
        "javascript",
        "kotlin",
        "lua",
        "php",
        "powershell",
        "python",
        "ruby",
        "rust",
        "scala",
        "shell",
        "swift",
        "tsx",
        "typescript",
    }
)


def _is_code_syntax(syntax: str) -> bool:
    clean = syntax.strip().lower()
    return clean == "code" or clean in _CODE_LANGUAGES


PRIVATE_HOST_PATTERNS: tuple[str, ...] = (
    r"\b[a-zA-Z0-9_.-]+\.(?:internal|local|lan|corp|home\.arpa)\b",
    r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b",
    r"\b172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}\b",
    r"\b192\.168\.\d{1,3}\.\d{1,3}\b",
    r"\b169\.254\.\d{1,3}\.\d{1,3}\b",
    r"\b127\.\d{1,3}\.\d{1,3}\.\d{1,3}\b",
    r"\blocalhost\b",
)


_PRIVATE_HOST_RE = re.compile("|".join(PRIVATE_HOST_PATTERNS), re.IGNORECASE)


def mask_private_hosts(text: str) -> str:
    """Replace each private host name and private or loopback address in `text` with
    `<masked-host>` (#3032). `mask_secrets` leaves them as they are."""
    return _PRIVATE_HOST_RE.sub("<masked-host>", text)


def redact_text(text: str, syntax: Literal["code", "data"] | str = "data") -> str:
    """Sanitize and redact known credential and secret patterns in the input text.

    A URL in the text has its userinfo masked, whatever the scheme: `<masked-user>:<masked-password>`
    for a user and a password, and `<masked-user>` for a user with no password. See the module
    docstring for the rule.
    """
    if not text:
        return ""
    patterns = _SECRET_PATTERNS_CODE if _is_code_syntax(syntax) else _SECRET_PATTERNS_DATA
    result = text
    for pattern, replacement in patterns:
        result = pattern.sub(replacement, result)
    return result


@dataclass(frozen=True)
class SecretMatch:
    """First 1-based line and mask label where `redact_text` changes a text (#8947)."""

    line: int
    label: str


_MASKED_LABEL_RE: Final[re.Pattern[str]] = re.compile(r"<masked-[a-z0-9-]+>")


def find_secret(text: str, syntax: Literal["code", "data"] | str = "data") -> SecretMatch | None:
    """Return the line and `<masked-...>` label of the first change by `redact_text`, or `None`."""
    redacted = redact_text(text, syntax=syntax)
    if redacted == text:
        return None
    idx = next(
        (i for i, (a, b) in enumerate(zip(text, redacted, strict=False)) if a != b),
        min(len(text), len(redacted)),
    )
    line = text[:idx].count("\n") + 1
    matches = list(_MASKED_LABEL_RE.finditer(redacted))
    label = next(
        (match.group(0) for match in matches if match.end() > idx),
        next(
            (match.group(0) for match in matches if match.end() == idx),
            "<masked-secret>",
        ),
    )
    return SecretMatch(line=line, label=label)


def mask_secrets(text: str, syntax: Literal["code", "data"] | str = "data") -> str:
    """Mask known secret patterns, tokens, and credentials in the input text."""
    return redact_text(text, syntax=syntax)


sanitize_secrets = mask_secrets


def mask_dict_secrets(data: Any, syntax: Literal["code", "data"] | str = "data") -> Any:
    """Recursively mask secrets in string values across dictionaries and lists."""
    if isinstance(data, dict):
        return {k: mask_dict_secrets(v, syntax=syntax) for k, v in data.items()}
    if isinstance(data, list):
        return [mask_dict_secrets(item, syntax=syntax) for item in data]
    if isinstance(data, str):
        return mask_secrets(data, syntax=syntax)
    return data


def is_secret_parameter_name(name: str) -> bool:
    """Whether the name of a tool parameter or an argument suggests a secret value (#3222)."""
    lowered = name.lower()
    return any(word in lowered for word in CONST_MCP_SECRET_PARAMETER_WORDS)


def mask_secret_named_values(data: Any) -> Any:
    """Replace each value under a secret-suggesting name, at any depth of dicts and lists.

    `mask_secrets` finds a secret by its form, and a key such as `api_key` hides a value of any
    form. So the name decides, and `mask_secrets` stays the second guard on the text that remains.
    """
    if isinstance(data, dict):
        return {
            key: CONST_REDACTED_LOG_VALUE
            if is_secret_parameter_name(str(key))
            else mask_secret_named_values(value)
            for key, value in data.items()
        }
    if isinstance(data, list):
        return [mask_secret_named_values(item) for item in data]
    return data


def drop_credential_keys(data: Any) -> Any:
    """Drop each entry under a secret-suggesting name, at any depth of dicts and lists (#4147).

    The name rule is `is_secret_parameter_name`, the one record of a secret-suggesting name
    (SECURITY.md rule 12). A number or a boolean under such a name, such as `token_budget`,
    stays, because a number or a boolean is no credential: every credential of the settings
    is text.
    """
    if isinstance(data, dict):
        kept: dict[Any, Any] = {}
        for key, value in data.items():
            if is_secret_parameter_name(str(key)) and not isinstance(value, int | float):
                continue
            kept[key] = drop_credential_keys(value)
        return kept
    if isinstance(data, list):
        return [drop_credential_keys(item) for item in data]
    return data


def mask_uri_credentials(uri: str) -> str:
    """Mask the credentials in the userinfo of a URL/URI, and keep everything else.

    A user beside a password stays and the password becomes `***`. A password with no user, and
    a user with no password, become `***` whole: a service can take a token as the user name, and
    the parser cannot tell a token from a harmless name such as `git`. See the module docstring.
    """
    if not uri:
        return ""
    try:
        u = httpx2.URL(uri)
    except httpx2.InvalidURL:
        return "<masked-url>"
    if "@" in uri and not u.userinfo:
        return "<masked-url>"
    if u.username and u.password:
        return str(u.copy_with(username=u.username, password=_URL_MASK))
    if u.username or u.password:
        return str(u.copy_with(username=_URL_MASK, password=None))
    return uri


def is_secret_field(key: str, full_path: str, secret_options: frozenset[str]) -> bool:
    """Whether a config key, or its dotted path, names a canonical secret option."""
    return full_path in secret_options or key in secret_options


_SENSITIVE_ARG_FLAGS: frozenset[str] = frozenset(
    {"--password", "-p", "--token", "--api-key", "--secret", "--auth-token"}
)
_SENSITIVE_ARG_PREFIXES: tuple[str, ...] = (
    "--password=",
    "-p=",
    "--token=",
    "--api-key=",
    "--secret=",
    "--auth-token=",
)


def sanitize_command_args_for_display(command: list[str]) -> list[str]:
    """Mask sensitive argument values in command list before terminal printing."""
    sanitized: list[str] = []
    skip_next = False
    for arg in command:
        if skip_next:
            sanitized.append("<masked>")
            skip_next = False
            continue
        if arg in _SENSITIVE_ARG_FLAGS:
            sanitized.append(arg)
            skip_next = True
        elif any(arg.startswith(prefix) for prefix in _SENSITIVE_ARG_PREFIXES):
            key = arg.split("=", 1)[0]
            sanitized.append(f"{key}=<masked>")
        else:
            sanitized.append(mask_secrets(arg))
    return sanitized


def sanitize_telemetry_endpoint(endpoint: str) -> str:
    """Sanitize OTLP collector URL to prevent leaking internal network topology and credentials."""
    if not endpoint:
        return ""
    try:
        parsed = urlsplit(endpoint)
        host = parsed.hostname or ""
        if not host:
            return "<internal-endpoint>"
        port = parsed.port
        if is_loopback_host(host):
            clean_host = host
        else:
            try:
                ip = ipaddress.ip_address(host)
                clean_host = host if ip.is_global else "internal-ip"
            except ValueError:
                clean_host = host

        clean_url = httpx2.URL(
            scheme=parsed.scheme or "http",
            host=clean_host,
            port=port,
            path=parsed.path or "",
            query=parsed.query.encode("utf-8") if parsed.query else None,
            fragment=parsed.fragment or None,
        )
        return str(clean_url)
    except ValueError, TypeError, AttributeError, httpx2.InvalidURL:
        return "<internal-endpoint>"


_PROMPT_BOUNDARY_TAGS: tuple[str, ...] = (
    "target_code_to_review",
    "untrusted_code_diff",
    "project_conventions_context",
    "untrusted_segment_content",
    "untrusted_finding_excerpts",
    "untrusted_findings_input",
    "untrusted_segment_outputs",
    "review_metadata_context",
    "untrusted_related_files",
    "instruction",
    "instructions",
    "system",
    "prompt",
)


def sanitize_prompt_boundary_tags(text: str) -> str:
    """Sanitize XML-style boundary opening and closing tags in untrusted content."""
    if not text:
        return ""
    sanitized = text
    for tag in _PROMPT_BOUNDARY_TAGS:
        sanitized = sanitized.replace(f"<{tag}>", f"&lt;{tag}&gt;")
        sanitized = sanitized.replace(f"<{tag} ", f"&lt;{tag} ")
        sanitized = sanitized.replace(f"</{tag}>", f"&lt;/{tag}&gt;")
    return sanitized
