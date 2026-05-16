#!/usr/bin/env bash
# =============================================================================
# GTM Revenue Intel — Mac Setup
#
# This is the safest setup method for work laptops with strict security
# policies. It never requires admin/sudo privileges, never installs anything
# globally, and all dependencies are isolated inside Python virtual environments.
#
# Prerequisites (install before running):
#   1. Python 3.10+     https://www.python.org/downloads/macos/
#   2. Salesforce CLI   https://developer.salesforce.com/tools/salesforcecli
#      Then authenticate: sf org login web
#   3. Claude Code CLI  npm install -g @anthropic-ai/claude-code
#      (or install Claude Desktop from claude.ai/download)
#
# Run:
#   bash setup-mac.sh
# =============================================================================

set -euo pipefail

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; NC='\033[0m'
ok()   { echo -e "${GREEN}✓${NC} $*"; }
warn() { echo -e "${YELLOW}⚠${NC}  $*"; }
die()  { echo -e "${RED}✗${NC}  $*"; exit 1; }

echo ""
echo "🚀 GTM Revenue Intel — Setup"
echo "=============================="
echo ""

# ── Paths ──────────────────────────────────────────────────────────────────────
BASE="$HOME/Claude Code"
GONG_DIR="$BASE/gong-mcp"
SF_DIR="$BASE/sf-sibling-mcp"
PLUGIN_DIR="$BASE/gtm-revenue-intel"
CLAUDE_CONFIG="$HOME/Library/Application Support/Claude/claude_desktop_config.json"

# ── Sanity checks ──────────────────────────────────────────────────────────────
echo "Checking prerequisites..."

[[ -d "$GONG_DIR" ]]   || die "gong-mcp folder not found at $GONG_DIR"
[[ -d "$SF_DIR" ]]     || die "sf-sibling-mcp folder not found at $SF_DIR"
[[ -d "$PLUGIN_DIR" ]] || die "gtm-revenue-intel folder not found at $PLUGIN_DIR"

command -v python3 &>/dev/null || die "python3 not found — install from https://www.python.org/downloads/macos/"

if ! python3 -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" 2>/dev/null; then
  PY_VER=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>/dev/null || echo "?")
  die "Python $PY_VER is too old. Need 3.10+. Download from https://www.python.org/downloads/macos/"
fi

command -v sf &>/dev/null || die "Salesforce CLI (sf) not found — install from https://developer.salesforce.com/tools/salesforcecli"

ok "Prerequisites look good"

# ── Remove macOS quarantine flags ──────────────────────────────────────────────
echo ""
echo "Clearing macOS quarantine flags..."
xattr -dr com.apple.quarantine "$GONG_DIR" 2>/dev/null || true
xattr -dr com.apple.quarantine "$SF_DIR" 2>/dev/null || true
xattr -dr com.apple.quarantine "$PLUGIN_DIR" 2>/dev/null || true
ok "Quarantine flags cleared"

# ── Gong credentials ───────────────────────────────────────────────────────────
echo ""
echo "Gong API credentials"
echo "  (Get these from: Gong Settings → API → Access Keys → Create New Key)"
echo ""

if [[ -f "$GONG_DIR/.env" ]]; then
  ok "Gong .env already exists — skipping. Delete it to re-enter credentials."
else
  echo -n "  Gong Access Key: "
  read -r GONG_KEY
  echo -n "  Gong Access Secret: "
  read -r GONG_SECRET
  [[ -n "$GONG_KEY" && -n "$GONG_SECRET" ]] || die "Both Gong credentials are required"
  cat > "$GONG_DIR/.env" <<ENVEOF
GONG_ACCESS_KEY=$GONG_KEY
GONG_ACCESS_SECRET=$GONG_SECRET
ENVEOF
  ok "Gong .env written"
fi

# ── Salesforce org ─────────────────────────────────────────────────────────────
echo ""
echo "Detecting Salesforce org..."
SF_ORG=$(sf org list --json 2>/dev/null \
  | python3 -c "
import json, sys
data = json.load(sys.stdin)
orgs = data.get('result', {}).get('nonScratchOrgs', [])
pick = orgs[0] if orgs else None
print(pick['username'] if pick else '')
" 2>/dev/null || echo "")

if [[ -z "$SF_ORG" ]]; then
  warn "No authenticated Salesforce org found."
  echo -n "  Enter your Salesforce username (e.g. you@company.com): "
  read -r SF_ORG
  [[ -n "$SF_ORG" ]] || die "Salesforce username is required"
fi
ok "Salesforce org: $SF_ORG"

# ── Python virtual environments ────────────────────────────────────────────────
echo ""
echo "Setting up Python environments..."

if [[ ! -f "$GONG_DIR/venv/bin/python" ]]; then
  python3 -m venv "$GONG_DIR/venv"
  "$GONG_DIR/venv/bin/pip" install -r "$GONG_DIR/requirements.txt" -q
  ok "gong-mcp venv created"
else
  ok "gong-mcp venv already exists — skipping"
fi

if [[ ! -f "$SF_DIR/venv/bin/python" ]]; then
  python3 -m venv "$SF_DIR/venv"
  "$SF_DIR/venv/bin/pip" install -r "$SF_DIR/requirements.txt" -q
  ok "sf-sibling-mcp venv created"
else
  ok "sf-sibling-mcp venv already exists — skipping"
fi

# ── Claude Desktop config ──────────────────────────────────────────────────────
echo ""
echo "Updating Claude Desktop config..."

if pgrep -x "Claude" &>/dev/null; then
  warn "Claude Desktop is running — QUIT IT NOW before continuing."
  warn "The config will be overwritten by Claude Desktop otherwise."
  echo -n "  Press Enter once Claude Desktop is closed..."
  read -r
fi

GONG_KEY_STORED=$(grep GONG_ACCESS_KEY "$GONG_DIR/.env" | cut -d= -f2-)
GONG_SECRET_STORED=$(grep GONG_ACCESS_SECRET "$GONG_DIR/.env" | cut -d= -f2-)

python3 - "$SF_ORG" "$GONG_DIR" "$SF_DIR" "$GONG_KEY_STORED" "$GONG_SECRET_STORED" <<'PYEOF'
import json, sys
from pathlib import Path

sf_org, gong_dir, sf_dir, gong_key, gong_secret = sys.argv[1:6]

config_path = Path.home() / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
config_path.parent.mkdir(parents=True, exist_ok=True)

config = {}
if config_path.exists():
    try:
        config = json.loads(config_path.read_text())
    except json.JSONDecodeError:
        pass

config.setdefault("mcpServers", {})

config["mcpServers"]["gong"] = {
    "command": f"{gong_dir}/venv/bin/python",
    "args": [f"{gong_dir}/server.py"],
    "env": {
        "GONG_ACCESS_KEY": gong_key,
        "GONG_ACCESS_SECRET": gong_secret,
    }
}
config["mcpServers"]["salesforce-analytics"] = {
    "command": f"{sf_dir}/venv/bin/python",
    "args": [f"{sf_dir}/server.py"],
    "env": {"SF_TARGET_ORG": sf_org}
}

config_path.write_text(json.dumps(config, indent=2))
print("ok")
PYEOF
ok "Claude Desktop config updated"

# ── Claude Code CLI MCP registration ──────────────────────────────────────────
echo ""
echo "Registering MCP servers with Claude Code CLI..."

GONG_KEY_STORED=$(grep GONG_ACCESS_KEY "$GONG_DIR/.env" | cut -d= -f2-)
GONG_SECRET_STORED=$(grep GONG_ACCESS_SECRET "$GONG_DIR/.env" | cut -d= -f2-)

if command -v claude &>/dev/null; then
  claude mcp add gong \
    --scope user \
    -e "GONG_ACCESS_KEY=$GONG_KEY_STORED" \
    -e "GONG_ACCESS_SECRET=$GONG_SECRET_STORED" \
    -- "$GONG_DIR/venv/bin/python" "$GONG_DIR/server.py" 2>/dev/null \
    && ok "gong MCP added to Claude Code CLI" \
    || warn "gong MCP already registered (skipped)"

  claude mcp add salesforce-analytics \
    --scope user \
    -e "SF_TARGET_ORG=$SF_ORG" \
    -- "$SF_DIR/venv/bin/python" "$SF_DIR/server.py" 2>/dev/null \
    && ok "salesforce-analytics MCP added to Claude Code CLI" \
    || warn "salesforce-analytics MCP already registered (skipped)"
else
  warn "claude CLI not found — skipping Claude Code CLI MCP registration"
fi

# ── Install skills ─────────────────────────────────────────────────────────────
echo ""
echo "Installing skills..."
python3 "$PLUGIN_DIR/install_skills.py"

# ── Done ───────────────────────────────────────────────────────────────────────
echo ""
echo "=============================="
ok "Setup complete!"
echo ""
echo "  Next steps:"
echo "  1. Restart Claude Desktop"
echo "  2. Paste the warm-up prompt (warm-up-prompt.txt) into a new Cowork"
echo "     session and click 'Allow always' on every popup (~17 total)."
echo "     This takes ~1 minute and eliminates permission prompts forever."
echo ""

WARMUP="$PLUGIN_DIR/warm-up-prompt.txt"
if [[ -f "$WARMUP" ]]; then
  echo "────── COPY EVERYTHING BETWEEN THESE LINES ──────"
  cat "$WARMUP"
  echo "─────────────────────────────────────────────────"
fi

echo ""
echo "  3. Test it works:"
echo "     /gong-analysis Show me what customers mentioned most this quarter"
echo ""
