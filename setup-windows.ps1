# =============================================================================
# GTM Revenue Intel — Windows Setup (PowerShell)
#
# This is the safest setup method for work laptops with strict security
# policies. It never requires admin privileges and all dependencies are
# isolated inside Python virtual environments.
#
# Prerequisites (install before running):
#   1. Python 3.10+    https://www.python.org/downloads/windows/
#      During install: check "Add Python to PATH"
#   2. Salesforce CLI  https://developer.salesforce.com/tools/salesforcecli
#      After install, open a NEW terminal and run: sf org login web
#   3. Claude Code CLI (optional, for CLI use)
#      npm install -g @anthropic-ai/claude-code
#      (or just use Claude Desktop from claude.ai/download)
#
# Run in PowerShell (not cmd.exe):
#   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
#   .\setup-windows.ps1
# =============================================================================

$ErrorActionPreference = "Stop"

function ok   { Write-Host "✓ $args" -ForegroundColor Green }
function warn { Write-Host "⚠  $args" -ForegroundColor Yellow }
function die  { Write-Host "✗ $args" -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "🚀 GTM Revenue Intel — Windows Setup" -ForegroundColor Cyan
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""

# ── Paths ───────────────────────────────────────────────────────────────────────
$BASE        = "$env:USERPROFILE\Claude Code"
$GONG_DIR    = "$BASE\gong-mcp"
$SF_DIR      = "$BASE\sf-sibling-mcp"
$PLUGIN_DIR  = "$BASE\gtm-revenue-intel"
$CLAUDE_CONFIG_DIR = "$env:APPDATA\Claude"
$CLAUDE_CONFIG     = "$CLAUDE_CONFIG_DIR\claude_desktop_config.json"

# ── Sanity checks ───────────────────────────────────────────────────────────────
Write-Host "Checking prerequisites..."

if (-not (Test-Path $GONG_DIR))   { die "gong-mcp folder not found at $GONG_DIR" }
if (-not (Test-Path $SF_DIR))     { die "sf-sibling-mcp folder not found at $SF_DIR" }
if (-not (Test-Path $PLUGIN_DIR)) { die "gtm-revenue-intel folder not found at $PLUGIN_DIR" }

# Check Python
try {
    $pyVer = python --version 2>&1
    if ($pyVer -match "Python (\d+)\.(\d+)") {
        $major = [int]$Matches[1]; $minor = [int]$Matches[2]
        if ($major -lt 3 -or ($major -eq 3 -and $minor -lt 10)) {
            die "Python $major.$minor is too old. Need 3.10+. Download from https://www.python.org/downloads/windows/"
        }
    }
} catch {
    die "Python not found. Install from https://www.python.org/downloads/windows/ (check 'Add Python to PATH')"
}

# Check sf CLI
try { sf --version | Out-Null } catch { die "Salesforce CLI (sf) not found. Install from https://developer.salesforce.com/tools/salesforcecli" }

ok "Prerequisites look good"

# ── Gong credentials ─────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "Gong API credentials"
Write-Host "  (Get these from: Gong Settings → API → Access Keys → Create New Key)"
Write-Host ""

$envFile = "$GONG_DIR\.env"
if (Test-Path $envFile) {
    ok "Gong .env already exists — skipping. Delete it to re-enter credentials."
    $gongKey    = (Select-String -Path $envFile -Pattern "GONG_ACCESS_KEY=(.+)").Matches.Groups[1].Value
    $gongSecret = (Select-String -Path $envFile -Pattern "GONG_ACCESS_SECRET=(.+)").Matches.Groups[1].Value
} else {
    $gongKey    = Read-Host "  Gong Access Key"
    $gongSecret = Read-Host "  Gong Access Secret"
    if (-not $gongKey -or -not $gongSecret) { die "Both Gong credentials are required" }
    @"
GONG_ACCESS_KEY=$gongKey
GONG_ACCESS_SECRET=$gongSecret
"@ | Set-Content -Path $envFile -Encoding UTF8
    ok "Gong .env written"
}

# ── Salesforce org ───────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "Detecting Salesforce org..."

try {
    $sfJson = sf org list --json 2>$null | ConvertFrom-Json
    $orgs = $sfJson.result.nonScratchOrgs
    $sfOrg = if ($orgs -and $orgs.Count -gt 0) { $orgs[0].username } else { "" }
} catch { $sfOrg = "" }

if (-not $sfOrg) {
    warn "No authenticated Salesforce org found."
    $sfOrg = Read-Host "  Enter your Salesforce username (e.g. you@company.com)"
    if (-not $sfOrg) { die "Salesforce username is required" }
}
ok "Salesforce org: $sfOrg"

# ── Python virtual environments ──────────────────────────────────────────────────
Write-Host ""
Write-Host "Setting up Python environments..."

if (-not (Test-Path "$GONG_DIR\venv\Scripts\python.exe")) {
    python -m venv "$GONG_DIR\venv"
    & "$GONG_DIR\venv\Scripts\pip.exe" install -r "$GONG_DIR\requirements.txt" -q
    ok "gong-mcp venv created"
} else { ok "gong-mcp venv already exists — skipping" }

if (-not (Test-Path "$SF_DIR\venv\Scripts\python.exe")) {
    python -m venv "$SF_DIR\venv"
    & "$SF_DIR\venv\Scripts\pip.exe" install -r "$SF_DIR\requirements.txt" -q
    ok "sf-sibling-mcp venv created"
} else { ok "sf-sibling-mcp venv already exists — skipping" }

# ── Claude Desktop config ────────────────────────────────────────────────────────
Write-Host ""
Write-Host "Updating Claude Desktop config..."

# Check if Claude Desktop is running
$claudeProc = Get-Process -Name "Claude" -ErrorAction SilentlyContinue
if ($claudeProc) {
    warn "Claude Desktop is running — QUIT IT NOW before continuing."
    Read-Host "  Press Enter once Claude Desktop is closed"
}

New-Item -ItemType Directory -Force -Path $CLAUDE_CONFIG_DIR | Out-Null

$gongPython = "$GONG_DIR\venv\Scripts\python.exe" -replace "\\", "\\"
$gongServer = "$GONG_DIR\server.py" -replace "\\", "\\"
$sfPython   = "$SF_DIR\venv\Scripts\python.exe" -replace "\\", "\\"
$sfServer   = "$SF_DIR\server.py" -replace "\\", "\\"

$config = @{}
if (Test-Path $CLAUDE_CONFIG) {
    try { $config = Get-Content $CLAUDE_CONFIG -Raw | ConvertFrom-Json -AsHashtable } catch {}
}
if (-not $config.mcpServers) { $config.mcpServers = @{} }

$config.mcpServers["gong"] = @{
    command = "$GONG_DIR\venv\Scripts\python.exe"
    args    = @("$GONG_DIR\server.py")
    env     = @{ GONG_ACCESS_KEY = $gongKey; GONG_ACCESS_SECRET = $gongSecret }
}
$config.mcpServers["salesforce-analytics"] = @{
    command = "$SF_DIR\venv\Scripts\python.exe"
    args    = @("$SF_DIR\server.py")
    env     = @{ SF_TARGET_ORG = $sfOrg }
}

$config | ConvertTo-Json -Depth 10 | Set-Content -Path $CLAUDE_CONFIG -Encoding UTF8
ok "Claude Desktop config updated"

# ── Claude Code CLI MCP registration ─────────────────────────────────────────────
Write-Host ""
Write-Host "Registering MCP servers with Claude Code CLI..."

$claudeCmd = Get-Command claude -ErrorAction SilentlyContinue
if ($claudeCmd) {
    try {
        claude mcp add gong --scope user `
            -e "GONG_ACCESS_KEY=$gongKey" `
            -e "GONG_ACCESS_SECRET=$gongSecret" `
            -- "$GONG_DIR\venv\Scripts\python.exe" "$GONG_DIR\server.py" 2>$null
        ok "gong MCP added to Claude Code CLI"
    } catch { warn "gong MCP already registered (skipped)" }

    try {
        claude mcp add salesforce-analytics --scope user `
            -e "SF_TARGET_ORG=$sfOrg" `
            -- "$SF_DIR\venv\Scripts\python.exe" "$SF_DIR\server.py" 2>$null
        ok "salesforce-analytics MCP added to Claude Code CLI"
    } catch { warn "salesforce-analytics MCP already registered (skipped)" }
} else {
    warn "claude CLI not found — skipping Claude Code CLI MCP registration"
}

# ── Install skills ────────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "Installing skills..."
python "$PLUGIN_DIR\install_skills.py"

# ── Done ──────────────────────────────────────────────────────────────────────────
Write-Host ""
Write-Host "======================================" -ForegroundColor Green
ok "Setup complete!"
Write-Host ""
Write-Host "  Next steps:"
Write-Host "  1. Restart Claude Desktop"
Write-Host "  2. Paste the warm-up prompt (warm-up-prompt.txt) into a new"
Write-Host "     Cowork session and click 'Allow always' on every popup."
Write-Host "     This takes ~1 minute and eliminates permission prompts forever."
Write-Host ""

$warmupFile = "$PLUGIN_DIR\warm-up-prompt.txt"
if (Test-Path $warmupFile) {
    Write-Host "────── COPY EVERYTHING BETWEEN THESE LINES ──────" -ForegroundColor Yellow
    Get-Content $warmupFile
    Write-Host "─────────────────────────────────────────────────" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "  3. Test: /gong-analysis Show me what customers mentioned most this quarter"
Write-Host ""
