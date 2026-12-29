"""Repository-wide hygiene tests (REPO-xx). They guard the security posture of the lab itself."""

import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
MODULES = [
    "01-threat-modeling",
    "02-proof-of-reserve",
    "03-identity-security",
    "04-signature-security",
    "05-access-control",
    "06-oracle-security",
    "07-vault-security",
    "08-cross-chain-security",
    "09-web-api-security",
    "10-assessment-framework",
]
README_SECTIONS = [
    "Executive Summary",
    "Business Context",
    "Technical Background",
    "System Architecture",
    "Security Threats",
    "Security Assumptions",
    "Security Controls",
    "Test Environment",
    "Security Test Cases",
    "Expected Results",
    "Actual Results",
    "Residual Risks",
    "Financial Institution Implications",
    "References",
    "LinkedIn Article Draft",
]


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    return [ROOT / p for p in out if not p.startswith("contracts/lib/")]


@pytest.mark.parametrize(
    "name",
    [
        "README.md",
        "LICENSE",
        "SECURITY.md",
        "CONTRIBUTING.md",
        "docker-compose.yml",
        ".env.example",
        ".gitignore",
        "ARCHITECTURE.md",
        "THREAT_MODEL.md",
        "ROADMAP.md",
        "SECURITY_REQUIREMENTS.md",
        "PROGRESS.md",
        ".github/workflows/ci.yml",
        "docs/IMPLEMENTATION_PLAN.md",
    ],
)
def test_REPO_01_required_root_files_exist(name):
    assert (ROOT / name).is_file()


@pytest.mark.parametrize("module", MODULES)
def test_REPO_02_every_module_has_a_readme(module):
    assert (ROOT / module / "README.md").is_file()


# Modules whose README must have the full 15-section structure (grows as modules are implemented).
IMPLEMENTED_MODULES = [
    "01-threat-modeling",
    "02-proof-of-reserve",
    "03-identity-security",
    "04-signature-security",
    "05-access-control",
    "06-oracle-security",
    "07-vault-security",
    "08-cross-chain-security",
    "09-web-api-security",
]
ARTICLES = IMPLEMENTED_MODULES


@pytest.mark.parametrize("module", IMPLEMENTED_MODULES)
def test_REPO_03_implemented_module_readmes_have_all_mandatory_sections(module):
    text = (ROOT / module / "README.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## (\d+)\. (.+)$", text, flags=re.M)
    assert [h[1].strip() for h in headings] == README_SECTIONS
    assert "Status: Planned" not in text


def _compose():
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))


def test_REPO_04_compose_ports_bound_to_loopback_only():
    for name, svc in _compose()["services"].items():
        for port in svc.get("ports", []):
            assert str(port).startswith("127.0.0.1:"), f"{name} publishes {port} on a non-loopback interface"


def test_REPO_05_compose_images_pinned_by_digest_or_built_locally():
    services = _compose()["services"]
    built_here = {svc["image"] for svc in services.values() if "build" in svc}
    for name, svc in services.items():
        if "build" in svc or svc["image"] in built_here:
            continue
        assert "@sha256:" in svc["image"], f"{name} image is not digest-pinned"


def test_REPO_06_compose_has_no_default_secrets():
    raw = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "${POSTGRES_PASSWORD:?" in raw
    assert not re.search(r"POSTGRES_PASSWORD:\s*['\"]?[A-Za-z0-9]", raw)


def test_REPO_07_env_file_ignored_and_example_has_no_values_for_secrets():
    assert ".env" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^LAB_DEPLOYER_PRIVATE_KEY=$", example, flags=re.M)
    assert re.search(r"^POSTGRES_PASSWORD=CHANGE_ME$", example, flags=re.M)


def test_REPO_08_github_actions_pinned_to_commit_sha():
    for wf in (ROOT / ".github/workflows").glob("*.yml"):
        for ref in re.findall(r"uses:\s*([^\s#]+)", wf.read_text(encoding="utf-8")):
            assert re.fullmatch(r"[\w.-]+/[\w.-]+(/[\w./-]+)?@[0-9a-f]{40}", ref), f"{wf.name}: {ref} not SHA-pinned"


def test_REPO_09_no_private_key_material_in_repository():
    pattern = re.compile(r"(?i)(private[_-]?key|PRIVATE_KEY)\s*[:=]\s*['\"]?0x[0-9a-f]{64}")
    pem = re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")
    offenders = []
    for f in tracked_files():
        if not f.is_file() or f.suffix in {".lock"} or f.name == "test_repository_hygiene.py":
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        if pattern.search(text) or pem.search(text):
            offenders.append(str(f.relative_to(ROOT)))
    assert offenders == []


def test_REPO_10_solidity_pragmas_are_pinned():
    files = [f for d in ("src", "test", "script") for f in (ROOT / "contracts" / d).rglob("*.sol")]
    assert files, "no Solidity sources found"
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert "pragma solidity 0.8.39;" in text, f"{f.name} must pin solc 0.8.39"


@pytest.mark.parametrize("article", ARTICLES)
def test_REPO_11_linkedin_article_length(article):
    text = (ROOT / f"docs/articles/{article}.md").read_text(encoding="utf-8")
    body = text.split("<!-- article-start -->")[1].split("<!-- article-end -->")[0]
    words = len(re.findall(r"\b[\w'’-]+\b", body))
    assert 300 <= words <= 500, f"article body has {words} words"


@pytest.mark.parametrize(
    "path",
    [
        "infrastructure/anvil/healthcheck.sh",
        "infrastructure/anvil/Dockerfile",
        "backend/Dockerfile",
        "docker-compose.yml",
        "backend/app/main.py",
        "contracts/src/LabNetworkGuard.sol",
        ".env.example",
    ],
)
def test_REPO_12_gitattributes_force_lf(path):
    out = subprocess.run(
        ["git", "check-attr", "text", "eol", "--", path], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout
    assert f"{path}: eol: lf" in out, out
    assert f"{path}: text: unspecified" not in out and f"{path}: text: unset" not in out, out


def test_REPO_13_no_crlf_in_tracked_text_files():
    offenders = []
    for f in tracked_files():
        if not f.is_file():
            continue
        data = f.read_bytes()
        if b"\0" in data[:8000]:
            continue  # binary
        if b"\r" in data:
            offenders.append(str(f.relative_to(ROOT)))
    assert offenders == [], f"CR characters found (Windows line endings?): {offenders}"


def test_REPO_14_compose_never_interpolates_db_password_into_a_url():
    services = _compose()["services"]
    for name in ("backend", "migrate"):
        env = services[name]["environment"]
        assert "LAB_DATABASE_URL" not in env, "build the URL in the backend so the password is encoded"
        assert env["LAB_DB_HOST"] == "postgres"
    assert services["migrate"]["environment"]["LAB_DB_PASSWORD"].startswith("${POSTGRES_PASSWORD:?")


def test_REPO_15_api_container_gets_no_owner_or_demo_credentials():
    """Least privilege (CTL-22, CTL-27): the API uses the restricted role, and its secrets are files."""
    backend = _compose()["services"]["backend"]
    assert backend["environment"]["LAB_DB_USER"] == "rwa_app"
    assert "POSTGRES_PASSWORD" not in str(backend)
    assert not {k for k in backend["environment"] if re.search(r"PASSWORD|KEY|SECRET$", k)}
    assert backend["volumes"] == ["lab-secrets:/var/lib/lab/secrets:ro"]


def test_REPO_16_portal_dependencies_are_pinned_exactly_and_locked():
    pkg = json.loads((ROOT / "frontend/package.json").read_text(encoding="utf-8"))
    lock = json.loads((ROOT / "frontend/package-lock.json").read_text(encoding="utf-8"))
    for name, version in {**pkg["dependencies"], **pkg["devDependencies"]}.items():
        assert re.fullmatch(r"\d+\.\d+\.\d+", version), f"{name} is not pinned"
        assert lock["packages"][f"node_modules/{name}"]["version"] == version
    assert all("integrity" in p for path, p in lock["packages"].items() if path and not p.get("inBundle"))


def test_REPO_17_portal_policy_allows_no_inline_or_foreign_script():
    conf = (ROOT / "frontend/nginx.conf").read_text(encoding="utf-8")
    policy = re.search(r'Content-Security-Policy "([^"]+)"', conf)[1]
    assert "default-src 'none'" in policy and "script-src 'self';" in policy and "frame-ancestors 'none'" in policy
    assert "unsafe" not in policy and "http" not in policy and "*" not in policy
