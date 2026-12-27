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

In free text, a quote mark after the last `@` ends the URL. The mark and the text after it stay as
written, so a JSON document with a masked URL is still valid (#11350).

A user name with a `/`, `?` or `#` that is not percent-encoded is not valid userinfo. The parser
reads it as part of the host or the path, so the rule cannot mask it.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import re
import string
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any, Final, Literal
from urllib.parse import urlsplit

import httpx2

from devops_cli.config.constants import (
    CONST_MASKED_HOST,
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


# The shortest text after a credential word and a space that the rules read as a token.
_SPACED_VALUE_MIN_LENGTH = 10


def _mask_spaced_value(match: re.Match[str], group: int | str) -> str:
    """Mask the value after a credential word and a space, and keep the name of a next credential.

    In `secret DB_PASSWORD=value`, the text after the space is the name of a value. The rule for names
    runs last and needs the word `PASSWORD` to mask that value, so the word stays (#11894). A text
    before the word that is long enough for a token is masked.
    """
    text, start, end = match.string, match.start(group), match.end(group)
    before = text[match.start() : start]
    words = (word.start() for word in _CREDENTIAL_WORD_START_RE.finditer(text, start, end))
    name_end = next((word for word in words if _SPACED_NAME_RE.match(text, word)), None)
    if name_end is None:
        return before + "<masked-token>"
    prefix = text[start:name_end]
    if len(prefix) >= _SPACED_VALUE_MIN_LENGTH:
        prefix = "<masked-token>"
    return before + prefix + text[name_end : match.end()]


def _mask_credential_like_value(match: re.Match[str]) -> str:
    """Replace a keyword-prefixed value only when it looks like a credential."""
    value = match.group(1)
    if not _looks_like_a_credential(value) or not _has_a_token_shape(value):
        return match.group(0)
    return _mask_spaced_value(match, 1)


def _mask_bearer_token(match: re.Match[str]) -> str:
    """Mask a bearer token, and leave words and paths, such as `authentication/authorization`."""
    value = match["value"]
    has_both_cases = any(map(str.isupper, value)) and any(map(str.islower, value))
    if not (has_both_cases and any(char.isdigit() or char in "+~=" for char in value)):
        return match.group(0)
    return _mask_spaced_value(match, "value")


# The quote mark that ends a string, with the backslashes that a JSON document inside a string of
# another one has before it. A mark with a word after it, or after its brackets, ends no string.
_STRING_END = r"""(?<!\\)\\*+["'](?![}\])]*+\w)"""
_STRING_END_RE: Final[re.Pattern[str]] = re.compile(_STRING_END)
# The part of a URL after its last `@`, up to the end of the string that holds the URL.
_URL_REST_RE: Final[re.Pattern[str]] = re.compile(
    rf"""@(?:[^"'\\]|\\++(?!["']))*+(?={_STRING_END})"""
)


def _mask_url_candidate(match: re.Match[str], is_code: bool) -> str:
    """Redact the URL at the start of a text with no white space, and keep the text after its string.

    The whole text is read as one URL in two cases, so no secret in it becomes visible. With an `@`
    after the end of a string, that end can be a part of the password, or the text after it can hold
    the password of a second item. With a credential name after the URL, the rules for names can
    leave its value as written.
    """
    text = match.group(0)
    last_at = text.rfind("@")
    rest = _URL_REST_RE.match(text, last_at)
    if rest is None or _STRING_END_RE.search(text, 0, last_at):
        return _mask_url(text)
    after = text[rest.end() :]
    if _UNMASKED_NAME_RE.search(_mask_named_values(after, is_code)):
        return _mask_url(text)
    return _mask_url(text[: rest.end()]) + after


def _mask_url(candidate: str) -> str:
    """Redact embedded credentials from candidate URL found in free text."""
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


_COMMA_RE: Final[re.Pattern[str]] = re.compile(r"[^\S\r\n]*,")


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
    if value.startswith("[") and "]" not in value and _COMMA_RE.match(match.string, match.end()):
        # The bracket stays, so the rule for a list finds the items after this one.
        return masked.replace("=", "=[", 1)
    return masked


# One character of an assigned value. A backslash that starts an escaped quote mark, `\"` or `\'`,
# ends the value. JSON text writes a quote mark inside a string in that way. A mask of the
# backslash alone leaves a quote mark that ends the string early (#2569). A double backslash is one
# character, so a value never splits it. A document inside a string of another one has more
# backslashes before the mark, and the value ends before the first of them. The pattern reads such a
# run of backslashes as a whole, because its length doubles with each string around the document.
_VALUE_CHAR = r"""(?:[^\s\"',;\\]|(?>(?:\\\\)+)(?!\\?["'])|\\\\(?=["'])|\\(?![\\\"']))"""

# `pw` is a name only as a word of its own, as in `pw`, `DB_PW` and `dbPw`, because a Base64 value can
# end in `pw=`. In JSON text, the `n` of a line break is no letter of the word after it.
_PW_AFTER_A_MARK = r"pw(?:(?<![A-Za-z0-9]pw)|(?<=\\[nrt]pw))"
_PW = rf"(?:{_PW_AFTER_A_MARK}|pw(?-i:(?<=[a-z0-9]P[wW])))"
# The words at the end of a credential name. `tokens` and `secrets` are not in it, because their values
# are counts of the tokens of a model and names of secrets (#11540).
_LONG_CREDENTIAL_WORDS = (
    r"passwords?|passwd|passphrase|pwd|token|bearer|secret"
    r"|(?:api|access|secret|private|signing|encryption)[_-]?key"
)
_CREDENTIAL_WORDS = rf"{_LONG_CREDENTIAL_WORDS}|{_PW}"
# The whole name of another credential in the text after a value, such as `access_token`. One of 445
# Base64 values with `==` ends in `Pw==` after a small letter or a digit, so `dbPw` is no such name.
_NAME_START = r"(?:(?<![\w-])[\w-]{1,40})?"
_CREDENTIAL_NAME = rf"{_NAME_START}(?i:{_LONG_CREDENTIAL_WORDS}|{_PW_AFTER_A_MARK})"
# The words that the rules read with a space before the value, such as `Bearer value`.
_WORD_BEFORE_A_SPACE = r"(?i:token|bearer|basic|secret|password|api_key)"
# The next line of a text in a JSON string: the escape of a line break, and white space, a name with a
# separator, or such a word with a space (#11817). It ends a value with no quote marks, so the value
# does not take the name of the next one. The escape has more backslashes in a document inside a string
# of another one.
_NEXT_LINE = (
    r"""\\++(?-i:[nrt])(?:\s|[^\s\\"',;:=]+[^\S\r\n]*[:=]"""
    rf"""|(?:[^\s\\"',;:=]{{0,40}}[^\w\s\\"',;:=])?{_WORD_BEFORE_A_SPACE}[^\S\r\n])"""
)
# Such a name in the text after a `Bearer` token, or the first word of a credential with no name. A
# token can end in `/pw=`, so `pw` is no name here.
_NEXT_CREDENTIAL = rf"(?:{_NAME_START}(?i:{_LONG_CREDENTIAL_WORDS})(?:[\s:=]|\\{{0,15}}[\"'][^\S\r\n]*[:=])|(?i:basic)\s|-----BEGIN)"


# Each place where a credential word starts, also inside another word.
_CREDENTIAL_WORD_START_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?={_CREDENTIAL_WORDS})", re.IGNORECASE
)
# The credential word at the end of a name that has a separator and a value, masked or not. The mark
# after the name can have the backslashes of a document at any depth.
_SPACED_NAME = (
    rf"""(?:{_CREDENTIAL_WORDS})(?=(?:\\*+["'])?[^\S\r\n]*(?::=|=>|[:=])(?!=)[^\S\r\n]*\S)"""
)
_SPACED_NAME_RE: Final[re.Pattern[str]] = re.compile(_SPACED_NAME, re.IGNORECASE)


# The text between a name and the opening mark of its value.
_BEFORE_MARK = r"[^\S\r\n]*(?::=|=>|[:=])[^\S\r\n]*\[?b?"


def _before_no_mark_of_another_credential(mark: str) -> str:
    """Check that the next mark does not end the name or open the value of another credential.

    A log can cut the closing mark of a value. Then such a mark does not close the value.
    """
    return (
        rf"""(?!{_CREDENTIAL_NAME}(?:{mark}[^\S\r\n]*[:=]"""
        rf"""|(?:\\{{0,15}}["'])?{_BEFORE_MARK}{mark}))"""
    )


_KEYWORD_VALUE = (
    r"(?!<masked-)(?(quote)(?!:))(?P<value>(?:(?(quote)"
    + _before_no_mark_of_another_credential("[\"']")
    + rf"|(?!{_CREDENTIAL_NAME}{_BEFORE_MARK}[\"']|{_NEXT_LINE})){_VALUE_CHAR}){{8,}})"
)


def _at_word_start(first: str) -> str:
    """Match the first characters of a word, and check that a word starts there.

    In JSON text a line break is a backslash and an `n`, and that `n` is no letter of the word after
    it. The check comes after the characters, because `re` finds a plain start of a pattern fast.
    """
    return rf"{first}(?:(?<![A-Za-z0-9_]{first})|(?<=\\[nrt]{first}))"


# The start of an `sk-` key. After `\\t` or `\\n`, words in lower case with hyphens are a folder of a
# Windows path, such as `D:\\work\\tsk-0142-fix-login-timeout`.
_SK_START = (
    r"sk-(?:(?<![a-zA-Z0-9/\\]sk-)"
    r"|(?<=\\[nrt]sk-)(?!(?:[a-z0-9]{1,15}[-_])*[a-z0-9]{1,15}(?![A-Za-z0-9_-])))"
    r"(?<!task-sk-)(?<!subtask-sk-)"
)


# The rest of a value in quote marks, up to its closing mark, for a rule that reads only a part. An
# escaped mark and the apostrophe of YAML (`''`) or of a shell (`'\''`) are parts of the value. A log
# can cut the closing mark. Then the end of the JSON string around a value in `'` ends the reading,
# at each depth of JSON. White space is an escape in a document inside a string of another one.
_JSON_SPACE = r"(?:[^\S\r\n]|\\{1,15}[nrt])*"
_QUOTED_REST = (
    rf"""(?>(?:(?(double)|(?!\\{{0,15}}"(?:{_JSON_SPACE}[}}\]])*(?:{_JSON_SPACE}[,:]{_JSON_SPACE}"""
    r"""(?:\\{0,15}"|[{\[]|-?\d|true|false|null)|(?<=[}\]])(?:\s|\Z|\\{0,15}["nrt]))))"""
    + _before_no_mark_of_another_credential("(?P=quote)")
    + r"""(?:''|'\\{1,15}''|\\[\\"']?|(?!(?P=quote))[^\\\r\n]))*)"""
)


def _quoted(value: str) -> str:
    """Wrap the pattern of an assigned value in an optional pair of quote marks.

    In the pair, the closing mark ends the value, and no character before it does.

    The pair is the group `quote` and a closing quote mark of the same kind. A match with no
    opening quote mark has no closing one. A value such as the token in
    `"download_url":"https://example.com/f?token=<value>"` ends inside a string. The quote mark
    after it closes that string, and a mask that takes that mark breaks the JSON text (#2569).
    After an opening quote mark, the closing one stays optional, so a value with no closing mark
    is masked.
    """
    end = rf"(?(quote)(?:{_QUOTED_REST}(?P=quote)|(?P=quote))?)"
    return r"""(?P<quote>(?P<double>")|')?""" + value + end


# The rest of a bearer token after its letters, digits, `_`, `-` and dots (RFC 6750). In JSON text, PHP
# writes `/` as `\/` and .NET writes `+` as `\u002B`.
_ESCAPED_CHAR = r"\\{1,15}(?:/|u002[Bb])"
_BEARER_CHAR = rf"(?:[A-Za-z0-9._~+/-]|{_ESCAPED_CHAR})"
_BEARER_REST = rf"(?:(?=[~+/\\])(?:(?!{_NEXT_CREDENTIAL}){_BEARER_CHAR})*)?(?:={{1,2}}(?![\w=]))?"


# The rest of a bare value after the characters that the format of a rule holds. A bracket, `|`, `&`, `<`, `>`
# and a backtick end it, because they separate it from the text after it. A dot or a colon at the end is
# punctuation. A name with a parenthesis after it is a call.
_BARE_REST = (
    rf"(?:(?![\w.]*\()(?:[:@#$!?*^.]*(?!{_NEXT_CREDENTIAL})(?:[\w=%~+/-]|{_ESCAPED_CHAR}))+)?"
)


def _of_format(characters: str) -> str:
    """Match a value that starts with the characters of a format, to the end of the value."""
    return _quoted(characters) + rf"(?(quote)|{_BARE_REST})"


_NAMED_VALUE_MIN_LENGTH = 8
# The end of a JSON string with the next part of the document after it. A log can cut a Python
# dictionary inside the string, and then a value in it has no closing mark.
_JSON_STRING_END = r'"[}\]]*(?:,[^\S\r\n]?(?:["{\[]|-?\d|true|false|null)|(?<=[}\]])(?:\s|\Z))'
# The rest of a JSON key after its closing mark, as in `{"token=": [5]}`: a colon, and an item with no
# quote marks or the brackets before an item in quote marks. The mark of such a key opens no value.
_JSON_KEY_END = (
    r""":(?:[\[{]+\s*[}\]]"""
    r"""|[\[{]*(?:(?:-?\d[\d.eE+-]*|true|false|null)\s*[,}\]]|\\*["']))"""
)
# A name that ends in a credential word. The word is the end of the name, so `DB_PASSWORD`,
# `PGPASSWORD` and `dbPassword` match, and `max_tokens`, `password_file` and `secretName` do not.
# `OLDPWD` is a path, and the value of `existingSecret` and `imagePullSecret` is always the name of a
# Kubernetes Secret. The group `heading` holds a name that can stand before the names of other
# credentials, as in `passwords: {db_password: value}`.
_NAME = (
    rf"(?:(?P<password>(?P<heading>passwords|{_PW})|password|passwd|passphrase|(?<!old)pwd)"
    r"|(?P<token>token|bearer)"
    r"|(?P<secret>(?<!existing)(?<!imagepull)secret)"
    r"|(?P<key>(?:api|access|secret|private|signing|encryption)[_-]?key))"
)
# The text after a name, up to its value.
_SEPARATOR = r"""
    # A JSON document inside a string of another one has a backslash before each quote mark.
    (?P<key_quote>(?P<key_escape>\\)?(?:(?P<key_double>")|'))?
    # `==` compares two values.
    [^\S\r\n]*(?P<sep>(?>:=|=>|[:=]))(?!=)[^\S\r\n]*
    """
# White space in a list. In a document inside a string of another one, a line break is an escape.
_LIST_SPACE = r"(?:\s|\\(?-i:[nrt]))*+"
# A character of a value in quote marks, after the groups `open` and `mark` for its opening mark. The
# same mark ends the value. These do not end it: an escaped mark (`\"`, and `\\\"` in a document
# inside a string), and `''` (YAML) and `'\''` (shell). The mark that ends the outer string does.
_QUOTED_CHAR = r"""(?:\\\\\\[^\r\n]|''|'\\''|(?!(?P=open))(?:\\[^\r\n]|(?!(?P=mark))[^\\\r\n]))"""
# A check before such a character: the mark after it does not open the value of the next credential. A
# mark before a comma, a closing bracket or the end of the text ends a value, as in
# `{"api_key": "x my_secret="}`, and an escaped mark opens none.
_NO_NEXT_VALUE = _before_no_mark_of_another_credential(
    rf"(?!''|'\\'')(?P=open)(?!{_LIST_SPACE}(?:[,}}\]]|\Z))"
)
# A check before a value in quote marks: with a separator after its closing mark, the text is a name, as
# in `'passwords' => ['db_password' => 'value']`.
_NO_NAME_IN_MARKS = (
    r"""(?!(?P<name_mark>\\?["'])(?:(?!(?P=name_mark))(?:\\[^\r\n]|[^\\\r\n]))*+"""
    r"""(?P=name_mark)[^\S\r\n]*[:=])"""
)
# The name of the next credential with its separator and the start of its value.
_NEXT_NAME = (
    rf"""{_CREDENTIAL_NAME}(?:\\{{0,15}}["'])?[^\S\r\n]*(?::=|=>|[:=])(?:[^\S\r\n]+\S|\S{{8}})"""
)
# A name, its separator and its value, on one line.
_NAMED_VALUE_RE: Final[re.Pattern[str]] = re.compile(
    _NAME + _SEPARATOR + rf"""
    # The first item of a list that no pass masked, and a Python bytes literal.
    (?!\[{_LIST_SPACE}<masked-)"""
    r"""(?:\[[^\S\r\n]*)?(?:b(?=["']))?
    (?(heading)"""
    + _NO_NAME_IN_MARKS
    + r""")
    (?:
      # With no quote marks around the name, a mark can close a string of the program or of the
      # document, as in `"password: " + value` and `{"q": "password="}`.
      (?(key_quote)(?(key_double)|(?!"""
    + _JSON_STRING_END
    + r""")))
      (?P<open>(?(key_escape)\\|\\?)(?P<mark>["']))(?!<masked-)
      (?(key_quote)|(?![,:]?\s|[,:](?:["{\[]|(?:-?\d[\d.eE+-]*|true|false|null)\s*[,}\]])|[}\]]+(?:[,\s]|\Z)))
      (?:
        # A log can cut the closing mark. Then the value ends before the name of the next credential.
        # Fewer than 8 characters before the name are no value, as in the token `"s.<token>_pw="`.
        # The first `"` of a value in `'` can be the end of the outer JSON string. Then an apostrophe
        # further on does not end the value. The check ends at the end of the value, so it reads
        # each part of a line once. Each group is atomic, for the same reason.
        (?:(?<=")|(?!(?>(?:(?!(?P=open))(?:\\[^\r\n]|[^"'\\\r\n]))*)"""
    + _JSON_STRING_END
    + r"""))
        (?P<quoted>(?:"""
    + _NO_NEXT_VALUE
    + _QUOTED_CHAR
    + r"""){8,}+|(?:"""
    + _NO_NEXT_VALUE
    + _QUOTED_CHAR
    + r""")++(?=(?P=open)))(?=(?P=open)|[\w-])
        # A log can cut a document. Then the value has no closing mark, and it ends at the end of
        # the outer JSON string or of the line.
        |(?(key_quote)(?P<cut>(?>(?:(?!"[^\S\r\n]?(?:[,}\]\r\n]|\Z)|(?P=open))
          (?:\\\\\\[^\r\n]|\\[^\r\n]|(?!(?P=mark))[^\\\r\n]))+))|(?!))
      )
      |(?P<unclosed>(?(key_escape)\\|\\?)["'](?!"""
    + _JSON_KEY_END
    + r"""))?(?!<masked-)
      # A bracket ends a bare value after a key in quote marks, as in `{"password": 12345678}`. The
      # next parameter of a query ends each bare value, and the next line of a JSON string does.
      # The value of a heading ends before the name of the next credential.
      (?P<bare>(?:(?!&[\w.-]{1,40}=|"""
    + _NEXT_LINE
    + r"""|(?(heading)"""
    + _NEXT_NAME
    + r"""|(?!)))(?:(?(key_quote)[^\s"',;\\()\[\]{}]|"""
    + _VALUE_CHAR
    + r""")))+)
    )""",
    re.IGNORECASE | re.VERBOSE,
)
# The name of a credential in the value of another one, with its own value, as in
# `password: db_password: value`. The text before the word holds no name with a separator, because the
# rules for names would then take this name as the value of that one.
_INNER_NAME = (
    rf"""(?:(?!(?:{_CREDENTIAL_WORDS})[:=])[^\s"',;]){{0,60}}?"""
    rf"""(?:{_CREDENTIAL_WORDS})[^\S\r\n]*(?::=|=>|[:=])[^\S\r\n]*"""
)
_INNER_VALUE_RE: Final[re.Pattern[str]] = re.compile(
    _NAME
    + _SEPARATOR
    + rf"""(?P<pair>{_INNER_NAME}(?!{_INNER_NAME})(?P<value>"""
    # A shell reads `'one'two` as one value, so the rules for names mask all of such a text.
    + rf"""{_NO_NAME_IN_MARKS}(?P<open>\\?(?P<mark>["']))"""
    + rf"""(?:(?!{_JSON_STRING_END}){_QUOTED_CHAR})*+(?:(?P=open)(?!\w)|(?!(?P=open)))"""
    + rf"""|{_VALUE_CHAR}++))""",
    re.IGNORECASE | re.VERBOSE,
)
# How far before a name `_is_in_a_url` looks for the start of a URL.
_URL_START_LENGTH = 200
_SPACE_RE: Final[re.Pattern[str]] = re.compile(r"\s")
# The name of a third credential in a value, or a credential word with white space and a value after it.
_THIRD_NAME_RE: Final[re.Pattern[str]] = re.compile(
    rf"""(?:{_CREDENTIAL_WORDS})(?:(?:\\{{0,15}}["'])?[^\S\r\n]*[:=]|[^\S\r\n]+\S)""",
    re.IGNORECASE,
)
_THIRD_NAME_LENGTH = 100
# An item of a list with the white space before it. When a log cut the closing mark of an item, it ends
# at the end of the outer JSON string or of the line.
_LIST_ITEM = (
    rf"""{_LIST_SPACE}(?P<item>(?:b(?=["']))?{_NO_NAME_IN_MARKS}(?P<open>\\?(?P<mark>["']))"""
    rf"""(?:(?!{_JSON_STRING_END}){_QUOTED_CHAR})*+(?:(?P=open))?"""
    rf"""|(?:(?![\[\]]){_VALUE_CHAR})++)"""
)
# The item is optional here, so a search reads long white space with no item after it once.
_LIST_ITEM_RE: Final[re.Pattern[str]] = re.compile(f"{_LIST_ITEM}?", re.IGNORECASE)
# A list after a credential name, up to its bracket or its first item that is a list or an object. The
# items can be on the next lines.
_NAMED_LIST_RE: Final[re.Pattern[str]] = re.compile(
    _NAME + _SEPARATOR + rf"\[(?P<items>(?:(?:(?<=\[)|,){_LIST_ITEM}{_LIST_SPACE})++)",
    re.IGNORECASE | re.VERBOSE,
)
# A path of words, such as `repos/octo/repo/actions/secrets/NAME`.
_WORD_PATH_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:[a-z._-]+|[A-Z][A-Z_-]*)(?:/(?:[a-z._-]+|[A-Z][A-Z_-]*))+"
)
# The end of a credential name and its separator, for a text in lower case. This search costs much less
# than the pattern, and most log lines hold no such name.
_NAME_END_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:passwords?|passwd|passphrase|pwd?|token|bearer|secret|key)\\?[\"']?[^\S\r\n]*[:=]"
)
# The same search for a list.
_LIST_START_RE: Final[re.Pattern[str]] = re.compile(_NAME_END_RE.pattern + r"[=>]?[^\S\r\n]*\[")
# The same search for the name of another credential in the place of a value.
_INNER_START_RE: Final[re.Pattern[str]] = re.compile(
    _NAME_END_RE.pattern + r"""[=>]?[^\S\r\n]*[^\s"',;]{0,60}?""" + _NAME_END_RE.pattern
)
# What stands after a name when it has no value, or a value that a rule masked.
_MASKED_OR_EMPTY = r"""(?:\\*+["']?<masked-[a-z-]+>\\*+["']?|null\b|\\*+(?:"\\*+"|'\\*+'))"""
# A credential name with a value that no rule masked, in a text with no white space. `null` and an
# empty string are no values, and a list of them holds none. A name at the end of the text has its
# value after the white space, and the rules for names read both.
_UNMASKED_NAME_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?:{_CREDENTIAL_WORDS})\\*+[\"']?+[:=]++>?+"
    rf"(?!\Z|{_MASKED_OR_EMPTY}|\[(?:{_MASKED_OR_EMPTY},?)*+(?:\]|\Z))",
    re.IGNORECASE,
)
_NUMBER_RE: Final[re.Pattern[str]] = re.compile(r"[+-]?\d+(?:\.\d*)?(?:e[+-]?\d+)?", re.IGNORECASE)
# A value that refers to something else.
_REFERENCE_RE: Final[re.Pattern[str]] = re.compile(
    r"""
    # The mask of another tool: `***REDACTED***`, `[REDACTED_SECRET]`, `<redacted>`, `***`, and
    # `(sensitive value)` of OpenTofu.
    [*\[(<]{0,3}(?:REDACTED|MASKED|HIDDEN)(?:_[A-Z]{1,12}){0,2}[*\])>]{0,3}
    |redacted|[\[(<](?:redacted|masked|hidden|not\ set)[\])>]
    |\*+|\(sensitive(?:(?:\ value)?\))?
    # A placeholder, `<name>` or `<YOUR_KEY>`, and the start of a format, `sk-ant-...`.
    |<[a-z][a-z0-9 _,.:;()/-]*>|<[A-Z][A-Z0-9 _-]*>|(?:[a-z]{2,6}[-_]){1,2}\.{3}
    # A variable: `$NAME`, `${NAME}`, `${NAME:-}` and `${NAME:?message}`.
    |\$[A-Z_][A-Z0-9_]*|\$\{[A-Za-z_]\w*(?:(?::?-)?\}|:?\?.*)
    # A key of the Secret of Argo CD, `$name-key`, and the output of a command, `$(command)`.
    |\$[a-z]+(?:[.:-][A-Za-z]+)+|\$\(.*
    # A template: `{{ name }}`, `${{ name }}` and `{name}`.
    |\$?\{\{[^{}]*\}\}|\{[a-z_][a-z0-9_.]*\}(?:\\n)?
    # A path in lower case, and a file of the repository with a line.
    |(?:~|\.{1,2})?(?:/[a-z0-9._-]+){2,}|~/[a-z0-9._-]+
    |[a-z0-9._-]+(?:/[a-z0-9._-]+)+\.[a-z]{2,5}(?::\d+(?::\w{1,20})?)?
    """,
    re.VERBOSE,
)
# The name of a Kubernetes Secret, with its namespace or not, or of a key in it, such as `tls-key`,
# `github-appID` and `.dockerconfigjson`.
_RESOURCE_NAME_RE: Final[re.Pattern[str]] = re.compile(
    r"(?:[a-z]{1,20}(?:-[a-z]{1,20})*/)?[a-z]{1,20}\d?(?:-[A-Za-z]{1,20}\d?)+|\.[a-z]{1,20}"
)
# A name of a program: words of letters in snake_case, UPPER_CASE or CamelCase.
_WORDS = (
    r"_*(?:[a-z]{1,20}(?:_[a-z]{1,20})*|[A-Z]{1,20}(?:_[A-Z]{1,20})*"
    r"|[a-z]{0,20}(?:[A-Z][a-z]{1,20})+)"
)
# Two or more words joined with `_` or a dot, such as `github_token` or `settings.api_key`.
_PROGRAM_NAME_RE: Final[re.Pattern[str]] = re.compile(rf"(?=[A-Za-z]*[._]){_WORDS}(?:\.{_WORDS})*")
# A call, `name(`. Only a dotted name can have a space before the parenthesis, because a comment in
# parentheses can follow a value.
_CALL_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?=\(*(?:[\w.]{{{_NAMED_VALUE_MIN_LENGTH}}}|[A-Za-z]*_))"
    rf"\(*{_WORDS}(?:\(|(?:\.{_WORDS})+[^\S\r\n]*\()"
)
# An unquoted expression of a program: a call, an index, a type, a dotted name or a name.
_CODE_NAME = r"[A-Za-z_]\w*"
_CODE_DOT = r"(?:\?\.|->|::|\.)"
_CODE_EXPRESSION_RE: Final[re.Pattern[str]] = re.compile(
    rf"[(\[{{&*$!@]*(?:{_CODE_NAME}(?:{_CODE_DOT}{_CODE_NAME})*[(\[<|]"
    rf"|(?:{_CODE_NAME}(?:{_CODE_DOT}{_CODE_NAME})+|{_WORDS})(?:[)\]}}:?=]|$))"
)


# A name between two strings that a program joins with no space, as in `"token="+token+"&page=2"`.
_JOINED_NAME_RE: Final[re.Pattern[str]] = re.compile(r"\+[A-Za-z_$][\w$.()\[\]]*\+?")


def _without_closing_marks(value: str) -> str:
    """Drop the marks at the end of a bare value that close something around it.

    They are the backtick of a Markdown code span and a bracket that no bracket in the value
    opens, with a dot, a colon or more brackets after it: `{db_password: value}` and
    `call(api_key=value).` Another character after the mark makes it a part of the value.
    """
    head = value.rstrip("`)]}.:")
    opened = sum(map(head.count, "([{")) - sum(map(head.count, ")]}"))
    for index in range(len(head), len(value)):
        if value[index] == "`" or (value[index] in ")]}" and opened <= 0):
            return value[:index]
        opened -= value[index] in ")]}"
    return value


# A path made of words, such as `docs/TESTING.md:12` and `/var/run/secrets/`. A word has letters of one
# case, digits only at its end, and no more than 15 characters. A relative path has the extension of a file.
# So a Base64 token with `/` is no path: of random tokens with 20 characters, 2 of 100 million match. Each
# part is read once.
_PATH_WORD = (
    r"(?:[a-z]{1,10}+\d{1,3}+[a-z]{0,2}+|[a-z]{1,15}+|[A-Z][a-z]{1,14}+|[A-Z]{1,15}+|\d{1,5}+)"
)
_PATH_PART = rf"\.?{_PATH_WORD}(?:[._-]{_PATH_WORD})*+"
_PATH_OF_WORDS_RE: Final[re.Pattern[str]] = re.compile(
    rf"(?:(?:~|\.{{1,2}})?(?:/{_PATH_PART}){{2,}}+/?"
    rf"|(?=\S*\.[a-z]{{2,5}}(?::\d{{1,5}})?\Z){_PATH_PART}(?:/{_PATH_PART})++)(?::\d{{1,5}})?"
)


def _is_a_path_of_words(value: str) -> bool:
    """Whether a value after the word "token" is the path of a file, in a code span or not (#11579)."""
    path = _without_closing_marks(value.lstrip("`")).rstrip(".:")
    return _PATH_OF_WORDS_RE.fullmatch(path) is not None


def _mask_token(match: re.Match[str], is_code: bool) -> str:
    """Mask an assigned token, and leave the path of a document or of a file with a token."""
    if _is_a_path_of_words(match["value"]):
        return match.group(0)
    return _mask_literal(match, "token=<masked-token>", is_code=is_code)


def _names_a_resource(match: re.Match[str], value: str) -> bool:
    """Whether the value names a Kubernetes Secret or a key in it, and does not hold it.

    A manifest writes `secret: devops-cli` or `secretKey: admin-password`, and a metric has the
    label `{secret="devops-cli"}`. In `webhook_secret=correct-horse`, the same form is a value.
    """
    if match["key_quote"] or not (match["secret"] or match["key"]):
        return False
    before = match.string[max(match.start() - 2, 0) : match.start()].strip()
    is_label = match["sep"] == "=" and before.endswith(("{", ","))
    return (match["sep"] == ":" or is_label) and _RESOURCE_NAME_RE.fullmatch(value) is not None


def _refers_to_a_value(match: re.Match[str], value: str, is_bare: bool) -> bool:
    """Whether the value of a credential name is a reference, a count or a sentence."""
    if _REFERENCE_RE.fullmatch(value) or _names_a_resource(match, value):
        return True
    if match["token"] and _is_a_path_of_words(value):
        return True
    if match["token"] and _NUMBER_RE.fullmatch(value):
        # `cost_per_token: "0.000001"` is a price. An integer in quote marks can be a token.
        return is_bare or "." in value
    if match["sep"] == ":" and (match["token"] or match["key"]):
        # A parser writes `Unexpected token: 'end of input'`.
        words = value.split()
        return len(words) > 1 and not any(
            _has_a_token_shape(word.strip(string.punctuation)) for word in words
        )
    return False


def _is_program_text(match: re.Match[str], value: str, is_code: bool) -> bool:
    """Whether a bare value is a word of prose or an expression of a program."""
    if _CALL_RE.match(match.string, match.end("bare") - len(match["bare"].lstrip("`"))):
        return True
    if is_code and _CODE_EXPRESSION_RE.match(value):
        return True
    if not match["password"] and _PROGRAM_NAME_RE.fullmatch(value):
        return True
    # A colon is also prose punctuation (see `_mask_literal`).
    return match["sep"] == ":" and not _looks_like_a_credential(value.rstrip("."))


def _is_a_joined_name(match: re.Match[str], value: str) -> bool:
    """Whether the text after a quote mark of code is a name of the program, and not a string."""
    if match["key_quote"] or not (match["unclosed"] or value.endswith("+")):
        return False
    return _JOINED_NAME_RE.fullmatch(value) is not None


def _mask_named_value(match: re.Match[str], is_code: bool) -> str:
    """Mask the value of a credential name, and keep the name, the separator and the quote marks."""
    text = match.group(0)
    group = next(name for name in ("quoted", "cut", "bare") if match[name] is not None)
    is_bare = group == "bare" and match["unclosed"] is None
    start, value = match.start(group) - match.start(), match[group]
    if group == "bare":
        # In Markdown, a code span can hold the value alone, as in "secret: `find_secret`".
        start += len(value) - len(value.lstrip("`"))
        value = _without_closing_marks(value.lstrip("`"))
    if (
        len(value) < _NAMED_VALUE_MIN_LENGTH
        or _refers_to_a_value(match, value, is_bare)
        or (is_bare and _is_program_text(match, value, is_code))
        or (is_code and _is_a_joined_name(match, value))
    ):
        return text
    kind = next(kind for kind in ("password", "token", "secret", "key") if match[kind])
    label = "<masked-api-key>" if kind == "key" else f"<masked-{kind}>"
    # A bare value after a key in quote marks can be a JSON number, and a bare mask is not JSON.
    quote = (match["key_quote"] or "") if is_bare else ""
    return text[:start] + quote + label + quote + text[start + len(value) :]


def _mask_named_list(match: re.Match[str], mask_value: Callable[[re.Match[str]], str]) -> str:
    """Mask each item of a list after a credential name.

    The rule for one value reads the name with each item, so `null`, a reference and an item that is
    too short stay as they do after the name alone. A list after another word than a password word can
    hold names, such as `"qdrant-api-key": ["api-key", "read-only-api-key"]`, and the arguments of a
    command. There, an item is a credential only when it has the shape of a token.
    """
    name = match["password"] or match["token"] or match["secret"] or match["key"]
    head = f"{name}{match['key_quote'] or ''}{match['sep']}"

    def mask_item(item: re.Match[str]) -> str:
        value = item["item"] or ""
        if len(value) < _NAMED_VALUE_MIN_LENGTH:
            return item.group(0)
        text = value.strip("\\\"'")
        if not match["password"] and (
            not _has_a_token_shape(text) or _WORD_PATH_RE.fullmatch(text)
        ):
            return item.group(0)
        space = item.group(0).removesuffix(value)
        return space + _NAMED_VALUE_RE.sub(mask_value, head + value).removeprefix(head)

    start = match.start("items") - match.start()
    return match.group(0)[:start] + _LIST_ITEM_RE.sub(mask_item, match["items"])


def _mask_named_values(text: str, is_code: bool) -> str:
    """Mask the value of each credential name in a text."""
    lowered = text.lower()
    if not _NAME_END_RE.search(lowered):
        return text
    mask_value = partial(_mask_named_value, is_code=is_code)
    masked = _NAMED_VALUE_RE.sub(mask_value, text)
    if not _LIST_START_RE.search(lowered):
        return masked
    return _NAMED_LIST_RE.sub(partial(_mask_named_list, mask_value=mask_value), masked)


def _is_in_a_url(match: re.Match[str]) -> bool:
    """Whether two names stand in a URL, or a URL starts after the first one.

    The rule for a URL reads the whole URL, and a mask on a part of it would show the rest.
    """
    first = max(match.start() - _URL_START_LENGTH, 0)
    url = match.string.rfind("://", first, match.end())
    return url >= 0 and _SPACE_RE.search(match.string, url, match.start()) is None


def _holds_a_third_name(match: re.Match[str]) -> bool:
    """Whether a mask on the second value would hide a name and show the value after that name."""
    end = match.end()
    name = _THIRD_NAME_RE.search(match.string, match.start("value"), end + _THIRD_NAME_LENGTH)
    return name is not None and name.start() < end


def _mask_inner_values(text: str, is_code: bool) -> str:
    """Mask the value in `password: db_password: value`, as it is with no name before the pair.

    The rules for names take `db_password:` as the value of `password`, and then no rule reads the
    text after it. The first name can also stand before its value and a message, as in
    `password: my-secret: login failed`. So this rule masks the second value and nothing else, and
    the rules for names decide on the text between them.
    """
    if not _INNER_START_RE.search(text.lower()):
        return text

    def mask_pair(match: re.Match[str]) -> str:
        if _is_in_a_url(match) or _holds_a_third_name(match):
            return match.group(0)
        before = match.group(0).removesuffix(match["pair"])
        return before + _mask_named_values(match["pair"], is_code)

    return _INNER_VALUE_RE.sub(mask_pair, text)


def _mask_basic_credentials(match: re.Match[str]) -> str:
    """Mask the value of Basic authentication: the Base64 form of `user:password` (RFC 7617).

    The word after "basic" is usually English, so the rule decodes it and looks for the user name
    and the colon. A log can cut the value at any place. One letter alone holds no byte.
    """
    value = match["value"]
    letters = value.rstrip("=")
    letters = letters[:-1] if len(letters) % 4 == 1 else letters
    raw = base64.b64decode(letters + "=" * (-len(letters) % 4))
    user, colon, _ = raw.partition(b":")
    is_pair = bool(colon) and user.isascii() and user.decode("ascii").isprintable()
    if not (is_pair and _has_a_token_shape(value)):
        return match.group(0)
    return match.group(0).replace(value, "<masked-basic-credentials>")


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
                _at_word_start("g") + r"(?:h[pour]_[A-Za-z0-9_]{10,}|hs_[A-Za-z0-9_.-]{36,}"
                r"|ithub_pat_[A-Za-z0-9_]{20,})\b"
            ),
            "<masked-github-token>",
        ),
        (
            re.compile(
                r"\b(?:password|passwd|pwd)[^\S\r\n]*(?P<sep>[:=])[^\S\r\n]*"
                + _quoted(_KEYWORD_VALUE),
                re.IGNORECASE,
            ),
            lambda match: _mask_literal(match, "password=<masked-password>", is_code=is_code),
        ),
        (
            re.compile(_SK_START + r"ant-[A-Za-z0-9_-]{19,}[A-Za-z0-9]\b"),
            "<masked-anthropic-key>",
        ),
        (
            re.compile(_SK_START + r"(?!ant-)[A-Za-z0-9_-]{19,}[A-Za-z0-9]\b"),
            "<masked-openai-key>",
        ),
        (re.compile(_at_word_start("A") + r"(?:KIA|SIA)[0-9A-Z]{16}\b"), "<masked-aws-key-id>"),
        (
            re.compile(
                r"\b(?:token|auth_token)[^\S\r\n]*(?P<sep>[:=])[^\S\r\n]*"
                + _quoted(_KEYWORD_VALUE),
                re.IGNORECASE,
            ),
            partial(_mask_token, is_code=is_code),
        ),
        (
            re.compile(
                r"(?:aws_secret_access_key|AWS_SECRET_ACCESS_KEY)[^\S\r\n]*[:=][^\S\r\n]*"
                + _of_format(r"[A-Za-z0-9/+=]{40}")
            ),
            "aws_secret_access_key=<masked-aws-secret>",
        ),
        (
            re.compile(
                r"(?:client_secret|client-secret|AZURE_CLIENT_SECRET)[^\S\r\n]*[:=][^\S\r\n]*"
                + _of_format(r"[A-Za-z0-9_\-~.]{20,}")
            ),
            "client_secret=<masked-client-secret>",
        ),
        (
            re.compile(
                _at_word_start("g")
                + r"(?:cloud[- ]?auth[- ]?token|oogle[-\s]?service[-\s]?account|cp_[A-Za-z0-9_]{20,})"
            ),
            "<masked-gcp-service-account>",
        ),
        (
            re.compile(
                r"\b(?:api[_-]?key|access[_-]?token|bearer[_-]?token|auth[_-]?token)"
                r"[^\S\r\n]*[:=][^\S\r\n]*"
                r"(?:(?P<quote>(?P<double>\")|')[A-Za-z0-9_\-.]{16,}"
                rf"(?=[\"'])(?:{_QUOTED_REST}(?P=quote))?"
                r"|(?![\"'])[A-Za-z0-9_\-.]{20,}\b(?![^\S\r\n]*\()" + _BARE_REST + ")",
                re.IGNORECASE,
            ),
            "api_key=<masked-api-key>",
        ),
        (
            re.compile(
                _at_word_start("eyJ")
                + r"[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
            ),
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
            # Laravel writes a number and `|` before its token.
            re.compile(
                _at_word_start("[Bb]") + r"(?i:earer)[^\S\r\n]+"
                rf"(?P<value>(?:\d{{1,20}}\|)?(?={_BEARER_CHAR}{{16}})[A-Za-z0-9_\-.]*{_BEARER_REST})"
            ),
            _mask_bearer_token,
        ),
        (
            re.compile(
                _at_word_start("[TtBbSsPpAa]")
                + r"(?i:(?<=t)oken|(?<=b)earer|(?<=s)ecret|(?<=p)assword|(?<=a)pi_key)"
                # An option with a space, such as `--password`, is no value: the word before its own
                # value is the next match. Such a text has no digit and no capital of a token.
                rf"[^\S\r\n]+(?!(?-i:[a-z_-]{{0,12}}-){_WORD_BEFORE_A_SPACE}[^\S\r\n])"
                rf"([A-Za-z0-9_\-.]{{{_SPACED_VALUE_MIN_LENGTH},}})\b{_BEARER_REST}"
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
            lambda match: _mask_url_candidate(match, is_code),
        ),
        (
            re.compile(
                _at_word_start("[hs]")
                + r"(?:(?<=h)v[sb]\.[A-Za-z0-9_-]{20,}|(?<=s)\.[A-Za-z0-9]{24})\b"
            ),
            "<masked-vault-token>",
        ),
        (
            re.compile(_at_word_start("glpat-") + r"[A-Za-z0-9_-]{20,}\b"),
            "<masked-gitlab-token>",
        ),
        (
            re.compile(r"https://hooks\.slack\.com/services/[A-Za-z0-9/_-]+"),
            "<masked-slack-webhook>",
        ),
        (
            re.compile(_at_word_start("hf_") + r"[A-Za-z0-9]{32,}\b"),
            "<masked-huggingface-token>",
        ),
        # The formats of the next four rules come from the rules of gitleaks 8.30.1.
        (
            re.compile(
                r"x(?:(?<![A-Za-z0-9]x)|(?<=\\[nrt]x))(?:ox[abeoprs]|app)-(?=[A-Za-z-]{0,12}\d)[A-Za-z0-9-]{10,}"
            ),
            "<masked-slack-token>",
        ),
        (re.compile(r"AIza[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])"), "<masked-google-api-key>"),
        (re.compile(r"npm_[A-Za-z0-9]{36}\b"), "<masked-npm-token>"),
        (
            re.compile(r"gl(?:sa_[A-Za-z0-9]{32}_[A-Fa-f0-9]{8}\b|c_[A-Za-z0-9+/]{32,}={0,3})"),
            "<masked-grafana-token>",
        ),
        (
            re.compile(
                _at_word_start("[Bb]") + r"(?i:asic)[^\S\r\n]+(?P<value>[A-Za-z0-9+/]{8,}={0,2})"
            ),
            _mask_basic_credentials,
        ),
    )


_SECRET_PATTERNS_DATA: tuple[tuple[re.Pattern[str], _Replacement], ...] = _build_secret_patterns(
    is_code=False
)
_SECRET_PATTERNS_CODE: tuple[tuple[re.Pattern[str], _Replacement], ...] = _build_secret_patterns(
    is_code=True
)
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], _Replacement], ...] = _SECRET_PATTERNS_DATA

# An unquoted word in a shell script is a literal value, so `bash` and `shell` have data syntax.
CODE_LANGUAGES: frozenset[str] = frozenset(
    {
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
        "swift",
        "tsx",
        "typescript",
    }
)


def _is_code_syntax(syntax: str) -> bool:
    clean = syntax.strip().lower()
    return clean == "code" or clean in CODE_LANGUAGES


PRIVATE_HOST_PATTERNS: tuple[str, ...] = (
    # The search starts at the first character of a word only. `\b` is true at each part of a word, so
    # the time grew with the square of its length, and a letter outside ASCII hid a part of a name.
    # A word with only dots and hyphens before the last part, such as `..local`, names no host.
    r"(?<![a-zA-Z0-9_.-])[.-]*[a-zA-Z0-9_][a-zA-Z0-9_.-]*"
    r"\.(?:internal|local|lan|corp|home\.arpa)\b",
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
    return _PRIVATE_HOST_RE.sub(CONST_MASKED_HOST, text)


# The most nested strings that the pass for nested JSON decodes and masks.
_NESTED_JSON_MAX_DEPTH: Final = 8
# A quote mark with 3, 7, 11 or more backslashes before it stays escaped after one string decode,
# so it can be the quote mark of a JSON document two strings deep or deeper. A run of 5, 9 or
# more backslashes holds an even number of backslashes after one decode and ends a string instead.
_NESTED_JSON_TRIGGER_RE: Final[re.Pattern[str]] = re.compile(r'(?<!\\)(?:\\\\\\\\)*\\\\\\"')
# One JSON string literal, from its opening quote mark to its closing one. A backslash takes the
# character after it, so an escaped quote mark ends no literal. A literal with no closing quote mark
# takes the rest of its line. Without that, a cut document starts a search at each later quote mark,
# and the time grows with the square of the length.
_JSON_STRING_LITERAL_RE: Final[re.Pattern[str]] = re.compile(
    r'"(?:[^"\\\n]++|\\[^\n])*+(?:"|\\?(?=\n|\Z))'
)


def _redact_flat(text: str, is_code: bool) -> str:
    """Mask the credentials of `text` at the one depth of strings that the rules read."""
    result = _mask_inner_values(text, is_code)
    for pattern, replacement in _SECRET_PATTERNS_CODE if is_code else _SECRET_PATTERNS_DATA:
        result = pattern.sub(replacement, result)
    # The names come last, so the label of a known format stays: `API_KEY=<masked-openai-key>`.
    return _mask_named_values(result, is_code)


def _has_deep_quote_mark(text: str) -> bool:
    """Whether `text` can hold a JSON document that the rules for one string do not read."""
    # `System.Text.Json` and other writers write a quote mark in a string as this escape.
    if "\\u0022" in text:
        return True
    # The search for a plain text comes first, because it costs much less on a log with no match.
    return '\\\\\\"' in text and _NESTED_JSON_TRIGGER_RE.search(text) is not None


# The escape of a quote mark inside a string of the document that a JSON string holds, or another
# escape pair. The second alternative is an apostrophe, which some writers escape too.
_INNER_QUOTE_RE: Final[re.Pattern[str]] = re.compile(r"\\\\\\u0022|\\u0027|\\.")


def _keep_quote_escape(match: re.Match[str]) -> str:
    """Write the escape of an inner quote mark so that one decode gives `\\u0022` or `\\u0027`."""
    escape = match.group(0)
    return "\\\\" + escape[-5:] if escape[-5:] in ("u0022", "u0027") else escape


def _is_json_document(text: str) -> bool:
    """Whether `text` is a JSON object or a JSON array."""
    if not text.lstrip().startswith(("{", "[")):
        return False
    try:
        json.loads(text)
    except ValueError, RecursionError:
        return False
    return True


def _decode_json_string(literal: str) -> str | None:
    """Return the text of a JSON string literal, or `None` when the literal is no JSON string."""
    try:
        decoded = json.loads(literal)
    except json.JSONDecodeError:
        return None
    return decoded if isinstance(decoded, str) else None


def _decode_for_mask(literal: str, is_code: bool) -> str | None:
    """Decode a JSON string so that the decode shows no part of a value that the rules mask.

    The rules read `\\u0022` in a value as letters, and a quote mark as the end of the value. So the
    mask runs on a string of text before its decode, and `Password=pass"word` shows no part.

    In a JSON document that mask can take the marks around a value, and then the document is no
    JSON. So a document is decoded first, and the quote marks inside its strings stay escapes.
    """
    document = _decode_json_string(_INNER_QUOTE_RE.sub(_keep_quote_escape, literal))
    if document is not None and _is_json_document(document):
        return document
    return _decode_json_string(_redact_flat(literal, is_code))


def _mask_nested_json_strings(text: str, is_code: bool, depth: int = 0) -> str:
    """Decode each JSON string that can hold a deeper document, mask it, and encode it again.

    The deepest document is masked first. The rules for one string can change a long run of
    backslashes in the text, and then the pass cannot decode the documents inside it (#11791).

    A string that the mask changed goes back as valid JSON between its quote marks. A string that
    the mask leaves as it was keeps its text. The pass stops at `_NESTED_JSON_MAX_DEPTH`.
    """
    if depth >= _NESTED_JSON_MAX_DEPTH:
        return text
    parts: list[str] = []
    last = 0
    for match in _JSON_STRING_LITERAL_RE.finditer(text):
        literal = match.group(0)
        # A string that holds no quote mark at the next depth holds no deeper JSON document, so it
        # needs no decode. This keeps a log with no such escape from a JSON parse for each string.
        if not _has_deep_quote_mark(literal):
            continue
        decoded = _decode_for_mask(literal, is_code)
        if decoded is None:
            continue
        masked = _redact_flat(_mask_nested_json_strings(decoded, is_code, depth + 1), is_code)
        if masked == _decode_json_string(literal):
            continue
        parts.append(text[last : match.start()])
        parts.append(json.dumps(masked))
        last = match.end()
    if last == 0:
        return text
    parts.append(text[last:])
    return "".join(parts)


def redact_text(text: str, syntax: Literal["code", "data"] | str = "data") -> str:
    """Sanitize and redact known credential and secret patterns in the input text.

    A URL in the text has its userinfo masked, whatever the scheme: `<masked-user>:<masked-password>`
    for a user and a password, and `<masked-user>` for a user with no password. See the module
    docstring for the rule.

    A JSON document that two or more strings hold has its keys read too (#11776).
    """
    if not text:
        return ""
    is_code = _is_code_syntax(syntax)
    if _has_deep_quote_mark(text):
        text = _mask_nested_json_strings(text, is_code)
    return _redact_flat(text, is_code)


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
