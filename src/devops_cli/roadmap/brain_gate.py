"""Single privacy, secret, injection, and action gate for every project-brain write (#9687).

Evaluates input text offline (zero network or subprocess calls) across three origin classes
(`workstation`, `job`, and `curator`) and returns only rule labels and boolean marks—never the
input text or any matched secret/private value.
"""

from __future__ import annotations

import ipaddress
import math
import os
import re
import tomllib
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from importlib import resources
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict

from devops_cli.config.env import CREDENTIALS
from devops_cli.config.settings import Settings, load_settings
from devops_cli.github.repo_ref import slug_of_run
from devops_cli.security.gitleaks import find_gitleaks_domain_config
from devops_cli.security.prompt_injection import scan_injection_text
from devops_cli.security.sanitizer import find_secret, mask_private_hosts

_ENTROPY_MIN_LENGTH: Final[int] = 32
_ENTROPY_MIN_BITS: Final[float] = 4.5
_TOKEN_RUN_RE: Final[re.Pattern[str]] = re.compile(r"[A-Za-z0-9_+/=-]{32,}")
_PURE_HEX_RE: Final[re.Pattern[str]] = re.compile(r"^[0-9a-fA-F]+$")
_UUID_RE: Final[re.Pattern[str]] = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)
_RUN_LINK: Final[str] = "run:"
_EMAIL_RE: Final[re.Pattern[str]] = re.compile(
    r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)
_FENCED_SHELL_RE: Final[re.Pattern[str]] = re.compile(
    r"^\s*```(?:sh|bash|zsh|shell|console)\b", re.IGNORECASE | re.MULTILINE
)
_DOLLAR_CMD_RE: Final[re.Pattern[str]] = re.compile(r"^\s*\$ ", re.MULTILINE)
_URL_RE: Final[re.Pattern[str]] = re.compile(r"https?://[^\s<>\"'`\])]+", re.IGNORECASE)
_IPV4_RE: Final[re.Pattern[str]] = re.compile(
    r"(?<![0-9.])\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?![0-9.])"
)
_IPV6_RE: Final[re.Pattern[str]] = re.compile(
    r"(?<![0-9a-fA-F:])(?:[0-9a-fA-F]{1,4}:){2,7}[0-9a-fA-F]{0,4}(?![0-9a-fA-F:])"
)
_SECURITY_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(?:GHSA-[a-z0-9]{4}-[a-z0-9]{4}-[a-z0-9]{4}|CVE-\d{4}-\d{4,}|advisory|vulnerability|exploit|bypass)\b",
    re.IGNORECASE,
)

type _IpAddr = ipaddress.IPv4Address | ipaddress.IPv6Address
type _IpNet = ipaddress.IPv4Network | ipaddress.IPv6Network


class GateOrigin(StrEnum):
    """Origin class of a brain write."""

    WORKSTATION = "workstation"
    JOB = "job"
    CURATOR = "curator"


class GateResult(BaseModel):
    """Privacy gate outcome holding only rule labels and marks, never matched values (#9687)."""

    model_config = ConfigDict(frozen=True)

    refused: str | None = None
    private_rules: tuple[str, ...] = ()
    injection: bool = False
    action: bool = False
    security: bool = False
    public_allowed: bool = True

    def value(self) -> dict[str, Any]:
        """Plain JSON-serializable view of the gate result."""
        return {
            "refused": self.refused,
            "private_rules": list(self.private_rules),
            "injection": self.injection,
            "action": self.action,
            "security": self.security,
            "public_allowed": self.public_allowed,
        }


@dataclass(frozen=True)
class CompiledGitleaksRule:
    """One compiled `[[rules]]` entry loaded from a gitleaks TOML configuration."""

    id: str
    pattern: re.Pattern[str]
    secret_group: int | None = None
    allowlist_regexes: tuple[re.Pattern[str], ...] = ()
    path_scoped: bool = False

    def matches(self, text: str) -> bool:
        """Return True when `text` has at least one match not excluded by `allowlist_regexes`.

        A match with an empty secret candidate counts as a match, and `allowlist_regexes` do not
        read that empty candidate (#12014)."""
        for match in self.pattern.finditer(text):
            candidate = (
                match.group(self.secret_group)
                if self.secret_group is not None and self.secret_group <= len(match.groups())
                else match.group(0)
            )
            if not candidate:
                return True
            if any(rx.search(candidate) for rx in self.allowlist_regexes):
                continue
            return True
        return False


_PUBLIC_RULES_CACHE: tuple[CompiledGitleaksRule, ...] | None = None
_PRIVATE_RULES_CACHE: dict[
    tuple[Path, int, int], tuple[tuple[CompiledGitleaksRule, ...], bool]
] = {}


def _lowercase_keys(value: Any) -> Any:
    """`value` of a parsed gitleaks TOML file with each key in lower case, at any depth. gitleaks
    ignores the letter case of a key, so the gate does too (#11996)."""
    if isinstance(value, Mapping):
        return {key.lower(): _lowercase_keys(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_lowercase_keys(item) for item in value]
    return value


def _names_a_key_twice(value: Any) -> bool:
    """Whether a table of `value` names one key in two letter cases. gitleaks does not use the
    order of the file to choose the value, so the gate cannot know which one the hook uses."""
    if isinstance(value, Mapping):
        names = {key.lower() for key in value}
        return len(names) < len(value) or any(map(_names_a_key_twice, value.values()))
    return isinstance(value, list) and any(map(_names_a_key_twice, value))


def _compile_gitleaks_toml(raw_toml: str) -> tuple[CompiledGitleaksRule, ...]:
    """Parse a gitleaks TOML string and compile every `[[rules]]` regex and regex allowlist."""
    if not raw_toml.strip():
        return ()
    return _compile_gitleaks_data(_lowercase_keys(tomllib.loads(raw_toml)))


def _compile_gitleaks_data(data: Mapping[str, Any]) -> tuple[CompiledGitleaksRule, ...]:
    """Compile every `[[rules]]` regex and regex allowlist of a parsed gitleaks TOML table, whose
    keys are in lower case (`_lowercase_keys`)."""
    compiled: list[CompiledGitleaksRule] = []
    for entry in data.get("rules", ()):
        rule_id = str(entry.get("id", "")).strip()
        regex_text = entry.get("regex")
        if not rule_id or not isinstance(regex_text, str) or not regex_text:
            continue
        secret_group_raw = entry.get("secretgroup")
        secret_group = int(secret_group_raw) if isinstance(secret_group_raw, int) else None
        allow_rxs = _compile_rule_allowlists(entry.get("allowlists", ()))
        compiled.append(
            CompiledGitleaksRule(
                id=rule_id,
                pattern=re.compile(regex_text),
                secret_group=secret_group,
                allowlist_regexes=allow_rxs,
                path_scoped=bool(entry.get("path")),
            )
        )
    return tuple(compiled)


def _has_extend_path(data: Mapping[str, Any]) -> bool:
    """Return True when a parsed gitleaks TOML table names a second file with `extend.path`.

    The gate reads one file only, so a file that extends another one has rules that the gate does
    not see (#11902). `extend.useDefault` names no file and stays allowed."""
    extend = data.get("extend")
    if not isinstance(extend, Mapping):
        return False
    path = extend.get("path")
    return isinstance(path, str) and bool(path.strip())


def _compile_rule_allowlists(
    allowlists: Sequence[Mapping[str, Any]],
) -> tuple[re.Pattern[str], ...]:
    patterns: list[re.Pattern[str]] = []
    for allowlist in allowlists:
        for regex_text in allowlist.get("regexes", ()):
            if isinstance(regex_text, str) and regex_text:
                patterns.append(re.compile(regex_text))
    return tuple(patterns)


def _read_packaged_gitleaks_toml() -> str:
    """Read `devops_cli/data/gitleaks.toml` from package data, falling back to repo `.gitleaks.toml`."""
    try:
        packaged = resources.files("devops_cli").joinpath("data/gitleaks.toml")
        if packaged.is_file():
            return packaged.read_text(encoding="utf-8")
    except FileNotFoundError, ModuleNotFoundError, OSError:
        pass
    for parent in Path(__file__).resolve().parents:
        candidate = parent / ".gitleaks.toml"
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8")
    return ""


def load_gitleaks_rules() -> tuple[CompiledGitleaksRule, ...]:
    """Load and cache the compiled public gitleaks rules from packaged `.gitleaks.toml`."""
    global _PUBLIC_RULES_CACHE
    if _PUBLIC_RULES_CACHE is None:
        _PUBLIC_RULES_CACHE = _compile_gitleaks_toml(_read_packaged_gitleaks_toml())
    return _PUBLIC_RULES_CACHE


def private_rule_file(settings: Settings) -> Path | None:
    """The private rule file of the gate: the one of `roadmap.brain.private_rules_path`, or, when
    the setting has no value, the one that the hook `gitleaks-domain` reads (#11732).

    A set value stands alone, also when its file is missing. So a pod with no ConfigMap has no
    private rules, and its gate makes nothing public."""
    named = settings.roadmap.brain.private_rules_path
    return find_gitleaks_domain_config() if named is None else named


def load_private_rules(path: Path | None) -> tuple[tuple[CompiledGitleaksRule, ...], bool]:
    """Load and cache compiled rules from `path`, returning `(rules, public_allowed)`."""
    if path is None:
        return (), False
    resolved = path.expanduser()
    try:
        stat = resolved.stat()
    except OSError:
        return (), False
    if stat.st_size == 0:
        return (), False
    cache_key = (resolved, stat.st_mtime_ns, stat.st_size)
    cached = _PRIVATE_RULES_CACHE.get(cache_key)
    if cached is not None:
        return cached
    try:
        raw = resolved.read_text(encoding="utf-8")
        parsed = tomllib.loads(raw)
        data = _lowercase_keys(parsed)
        rules = _compile_gitleaks_data(data)
    except OSError, tomllib.TOMLDecodeError, re.error:
        return (), False
    is_partial = _has_extend_path(data) or _names_a_key_twice(parsed)
    public_allowed = bool(rules) and not is_partial
    result = (rules, public_allowed)
    _PRIVATE_RULES_CACHE[cache_key] = result
    return result


def _shannon_entropy(token: str) -> float:
    length = len(token)
    if length == 0:
        return 0.0
    counts = Counter(token)
    return -sum((count / length) * math.log2(count / length) for count in counts.values())


def _without_run_hashes(text: str) -> str:
    """`text` with the slug of the repository in place of each line that is the link of a run. The
    number and the hash in the name of a run give many names the entropy of a secret (#11863). The
    slug stays, so a secret in its place is found."""
    lines = text.split("\n")
    for number, line in enumerate(lines):
        if line.startswith(_RUN_LINK):
            lines[number] = slug_of_run(line.removeprefix(_RUN_LINK)) or line
    return "\n".join(lines)


def _has_high_entropy_token(text: str) -> bool:
    for match in _TOKEN_RUN_RE.finditer(text):
        token = match.group(0)
        if len(token) < _ENTROPY_MIN_LENGTH:
            continue
        if _PURE_HEX_RE.match(token) or _UUID_RE.match(token):
            continue
        if _shannon_entropy(token) >= _ENTROPY_MIN_BITS:
            return True
    return False


def _has_process_credential(text: str, env: Mapping[str, str]) -> bool:
    for cred in CREDENTIALS:
        for var in cred.env_vars:
            secret = env.get(var, "")
            if secret and secret in text:
                return True
    return False


def _has_action_text(text: str, allowed_hosts: frozenset[str]) -> bool:
    if _FENCED_SHELL_RE.search(text) or _DOLLAR_CMD_RE.search(text) or "<!" in text:
        return True
    for match in _URL_RE.finditer(text):
        raw_url = match.group(0).rstrip(".,;:!?")
        try:
            host = (urlsplit(raw_url).hostname or "").casefold()
        except ValueError:
            # The address of a placeholder, such as `https://[your-host]:80`, names no host.
            return True
        if not host or host not in allowed_hosts:
            return True
    return False


def _extract_ip_literals(text: str) -> tuple[_IpAddr, ...]:
    found: list[_IpAddr] = []
    for regex in (_IPV4_RE, _IPV6_RE):
        for match in regex.finditer(text):
            try:
                found.append(ipaddress.ip_address(match.group(0)))
            except ValueError:
                continue
    return tuple(found)


def _parse_bypass_networks(entries: Iterable[str]) -> tuple[_IpNet, ...]:
    nets: list[_IpNet] = []
    for raw in entries:
        text = raw.strip()
        if not text:
            continue
        try:
            nets.append(ipaddress.ip_network(text, strict=False))
        except ValueError:
            continue
    return tuple(nets)


def _collect_private_rules(
    text: str,
    *,
    origin: GateOrigin,
    private_source: bool,
    public_rules: Sequence[CompiledGitleaksRule],
    private_rules: Sequence[CompiledGitleaksRule],
    bypass_ips: Sequence[str],
) -> tuple[tuple[str, ...], bool]:
    labels: list[str] = []
    if mask_private_hosts(text) != text:
        labels.append("private_host")
    for rule in public_rules:
        if not rule.path_scoped and rule.matches(text):
            labels.append(rule.id)
    for rule in private_rules:
        if rule.matches(text):
            labels.append(f"private_rule:{rule.id}")

    ips = _extract_ip_literals(text)
    bypass_nets = _parse_bypass_networks(bypass_ips)
    if ips and bypass_nets and any(ip in net for ip in ips for net in bypass_nets):
        labels.append("bypass_ip")
    if origin is GateOrigin.JOB and any(ip.is_global for ip in ips):
        labels.append("public_ip")
    if private_source:
        labels.append("private_source")
    security = bool(_SECURITY_RE.search(text))
    if security:
        labels.append("security")
    return tuple(dict.fromkeys(labels)), security


def _check_universal_refusal(text: str, env: Mapping[str, str]) -> str | None:
    if find_secret(text) is not None:
        return "secret"
    if _has_process_credential(text, env):
        return "secret_value"
    if _has_high_entropy_token(_without_run_hashes(text)):
        return "entropy"
    if _EMAIL_RE.search(text) is not None:
        return "email"
    return None


def gate_text(
    text: str,
    *,
    origin: GateOrigin = GateOrigin.WORKSTATION,
    settings: Settings | None = None,
    private_source: bool = False,
    env: Mapping[str, str] | None = None,
) -> GateResult:
    """Evaluate `text` for a brain write of `origin` without making any network request (#9687)."""
    active = settings if settings is not None else load_settings()
    process_env = os.environ if env is None else env
    public_rules = load_gitleaks_rules()
    priv_rules, public_allowed = load_private_rules(private_rule_file(active))
    private_labels, security = _collect_private_rules(
        text,
        origin=origin,
        private_source=private_source,
        public_rules=public_rules,
        private_rules=priv_rules,
        bypass_ips=active.cloudflare.access.bypass_ips,
    )

    refused = _check_universal_refusal(text, process_env)
    has_injection = bool(scan_injection_text(text))
    allowed_hosts = frozenset(
        h.strip().casefold() for h in active.roadmap.brain.url_hosts if h.strip()
    )
    has_action = _has_action_text(text, allowed_hosts)

    if origin is GateOrigin.JOB:
        if refused is None and has_injection:
            refused = "injection"
        elif refused is None and has_action:
            refused = "action"
        return GateResult(
            refused=refused,
            private_rules=private_labels,
            injection=False,
            action=False,
            security=security,
            public_allowed=public_allowed,
        )

    return GateResult(
        refused=refused,
        private_rules=private_labels,
        injection=has_injection,
        action=has_action,
        security=security,
        public_allowed=public_allowed,
    )


__all__ = [
    "CompiledGitleaksRule",
    "GateOrigin",
    "GateResult",
    "gate_text",
    "load_gitleaks_rules",
    "load_private_rules",
]
