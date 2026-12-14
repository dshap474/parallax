#!/usr/bin/env bash
# Validate both Parallax packages without invoking any model engine.
# Usage: tests/check-plugin.sh
set -uo pipefail
. "$(cd "$(dirname "$0")" && pwd)/lib.sh"

# --------------------------------------------------------------------------- #
# Manifests and versions
# --------------------------------------------------------------------------- #

_head "Marketplace and plugin manifests"
for file in \
  .claude-plugin/marketplace.json \
  .agents/plugins/marketplace.json \
  plugins/claude/plx/.claude-plugin/plugin.json \
  plugins/codex/plx/.codex-plugin/plugin.json \
  plugins/antigravity/plx/plugin.json; do
  if python3 -m json.tool "$PLX_ROOT/$file" >/dev/null 2>&1; then
    _pass "$file"
  else
    _fail "missing or invalid JSON: $file"
  fi
done

version_of() {
  sed -n 's/^[[:space:]]*"version": "\([^"]*\)".*/\1/p' "$1" | head -1
}

claude_version="$(version_of "$PLX_CLAUDE/.claude-plugin/plugin.json")"
codex_version="$(version_of "$PLX_CODEX/.codex-plugin/plugin.json")"
antigravity_version="$(version_of "$PLX_ANTIGRAVITY/plugin.json")"
market_version="$(version_of "$PLX_ROOT/.claude-plugin/marketplace.json")"
if [ "$claude_version" = "0.5.52" ] && [ "$claude_version" = "$codex_version" ] &&
   [ "$claude_version" = "$antigravity_version" ] &&
   [ "$claude_version" = "$market_version" ] &&
   grep -qx "v$claude_version" "$PLX_ROOT/README.md" &&
   grep -qx "Status: v$claude_version" "$PLX_ROOT/docs/SPEC.md"; then
  _pass "release surfaces agree at $claude_version"
else
  _fail "release version drift"
fi

# --------------------------------------------------------------------------- #
# Skill surfaces and polarity
# --------------------------------------------------------------------------- #

_head "Thirteen host-native skills per package"
claude_count="$(find "$PLX_CLAUDE/skills" -mindepth 2 -maxdepth 2 -name SKILL.md | wc -l | tr -d ' ')"
codex_count="$(find "$PLX_CODEX/skills" -mindepth 2 -maxdepth 2 -name SKILL.md | wc -l | tr -d ' ')"
antigravity_count="$(find "$PLX_ANTIGRAVITY/skills" -mindepth 2 -maxdepth 2 -name SKILL.md | wc -l | tr -d ' ')"
[ "$claude_count" = 13 ] && _pass "Claude skills: 13" || _fail "Claude skills: $claude_count"
[ "$codex_count" = 13 ] && _pass "Codex skills: 13" || _fail "Codex skills: $codex_count"
[ "$antigravity_count" = 13 ] && _pass "Antigravity skills: 13" || _fail "Antigravity skills: $antigravity_count"

for skill in "$PLX_CLAUDE"/skills/*/SKILL.md; do
  name="$(basename "$(dirname "$skill")")"
  declared_name="$(sed -n 's/^name:[[:space:]]*//p' "$skill" | head -1)"
  if [ "$declared_name" = "$name" ]; then
    _pass "Claude $name invocation: /plx:$name"
  else
    _fail "Claude $name repeats or changes the plugin namespace: $declared_name"
  fi
  if grep -qx 'disable-model-invocation: true' "$skill" &&
     grep -qx 'user-invocable: true' "$skill"; then
    _pass "Claude $name explicit-only"
  else
    _fail "Claude $name missing explicit-only metadata"
  fi
done
for skill in "$PLX_CODEX"/skills/*/SKILL.md; do
  name="$(basename "$(dirname "$skill")")"
  declared_name="$(sed -n 's/^name:[[:space:]]*//p' "$skill" | head -1)"
  if [ "$declared_name" = "$name" ]; then
    _pass "Codex $name invocation: \$plx:$name"
  else
    _fail "Codex $name repeats or changes the plugin namespace: $declared_name"
  fi
  metadata="$(dirname "$skill")/agents/openai.yaml"
  if [ -f "$metadata" ] && grep -q 'allow_implicit_invocation: false' "$metadata"; then
    _pass "Codex $name explicit-only"
  else
    _fail "Codex $name missing explicit-only metadata"
  fi
  case "$name" in
    claude) display_name="PLX::Claude" ;;
    gemini) display_name="PLX::Gemini" ;;
    devin) display_name="PLX::Devin" ;;
    grok) display_name="PLX::Grok" ;;
    help) display_name="PLX::Help" ;;
    review) display_name="PLX::Review" ;;
    kiss) display_name="PLX::KISS" ;;
    simplify) display_name="PLX::Simplify" ;;
    unknown-unknowns) display_name="PLX::UnknownUnknowns" ;;
    fanout-and-synthesize) display_name="PLX::FanoutAndSynthesize" ;;
    adversarial-verification) display_name="PLX::AdversarialVerification" ;;
    generate-and-filter) display_name="PLX::GenerateAndFilter" ;;
    ultracode) display_name="PLX::Ultracode" ;;
    *) display_name="" ;;
  esac
  if [ -n "$display_name" ] && grep -qx "  display_name: \"$display_name\"" "$metadata"; then
    _pass "Codex $name display: $display_name"
  else
    _fail "Codex $name display name is not PLX PascalCase"
  fi
  if grep -Fq "Use \$plx:$name " "$metadata"; then
    _pass "Codex $name default prompt uses the namespaced invocation"
  else
    _fail "Codex $name default prompt does not use \$plx:$name"
  fi
done

for skill in "$PLX_ANTIGRAVITY"/skills/*/SKILL.md; do
  name="$(basename "$(dirname "$skill")")"
  declared_name="$(sed -n 's/^name:[[:space:]]*//p' "$skill" | head -1)"
  if [ "$declared_name" = "$name" ]; then
    _pass "Antigravity $name invocation: \$plx:$name"
  else
    _fail "Antigravity $name repeats or changes the plugin namespace: $declared_name"
  fi
done

if [ -f "$PLX_CLAUDE/skills/codex/SKILL.md" ] &&
   [ -f "$PLX_CODEX/skills/claude/SKILL.md" ] &&
   [ ! -e "$PLX_CODEX/skills/codex" ] &&
   [ -f "$PLX_ANTIGRAVITY/skills/codex/SKILL.md" ] &&
   [ -f "$PLX_ANTIGRAVITY/skills/claude/SKILL.md" ] &&
   [ ! -e "$PLX_ANTIGRAVITY/skills/gemini" ]; then
  _pass "opposite-host passthroughs are platform-correct"
else
  _fail "opposite-host passthrough contract is wrong"
fi

passthrough_ok=1
for spec in \
  "$PLX_CLAUDE/skills/codex:codex:sol" "$PLX_CODEX/skills/claude:claude:opus" \
  "$PLX_ANTIGRAVITY/skills/codex:codex:sol" "$PLX_ANTIGRAVITY/skills/claude:claude:opus" \
  "$PLX_CLAUDE/skills/grok:grok:grok" "$PLX_CODEX/skills/grok:grok:grok" "$PLX_ANTIGRAVITY/skills/grok:grok:grok" \
  "$PLX_CLAUDE/skills/gemini:gemini:neon" "$PLX_CODEX/skills/gemini:gemini:neon" \
  "$PLX_CLAUDE/skills/devin:devin:swe-high" "$PLX_CODEX/skills/devin:devin:swe-high" "$PLX_ANTIGRAVITY/skills/devin:devin:swe-high"; do
  IFS=: read -r dir engine model <<< "$spec"
  skill="$dir/SKILL.md"
  grep -Fq -- "--name ask" "$skill" || passthrough_ok=0
  grep -Fq -- "\"engine\": \"$engine\"" "$skill" || passthrough_ok=0
  grep -Fq -- "\`$model\`" "$skill" || passthrough_ok=0
done
if grep -Fq 'FULL = ["codex", "claude", "devin"]' "$PLX_ROOT/shared/lib/plx_run/patterns/ask.py"; then
  :
else
  passthrough_ok=0
fi
if [ "$passthrough_ok" -eq 1 ]; then
  _pass "single-engine passthroughs run the ask workflow with their engine and default model"
else
  _fail "single-engine passthrough launch contract drift"
fi

simplify_contract_ok=1
for package_host in "$PLX_CLAUDE:Codex:sol:/plx:codex" "$PLX_CODEX:Claude:opus:\$plx:claude" "$PLX_ANTIGRAVITY:Codex:sol:\$plx:codex"; do
  package="${package_host%%:*}"
  settings="${package_host#*:}"
  engine="${settings%%:*}"
  settings="${settings#*:}"
  model="${settings%%:*}"
  passthrough="${settings#*:}"
  skill="$package/skills/simplify/SKILL.md"
  grep -Fq "\`$model\`" "$skill" || simplify_contract_ok=0
  grep -Fq -- '--name simplify' "$skill" || simplify_contract_ok=0
  for rubric in reuse simplification efficiency altitude; do
    grep -Fq "simplify-$rubric" "$skill" || simplify_contract_ok=0
  done
done
if [ "$simplify_contract_ok" -eq 1 ]; then
  _pass "Simplify keeps four opposite-engine Medium dimensions and host synthesis"
else
  _fail "Simplify fixed-shape contract drift"
fi

if grep -Eq 'plx-engine|plx-run run|--mode (ro|rw)' \
     "$PLX_CLAUDE"/skills/{kiss,help}/SKILL.md \
     "$PLX_CODEX"/skills/{kiss,help}/SKILL.md \
     "$PLX_ANTIGRAVITY"/skills/{kiss,help}/SKILL.md; then
  _fail "KISS and Help must remain context-only"
else
  _pass "KISS and Help are context-only"
fi

# Check launch contracts and cross-host copies; prose wording is not a runtime API.
review_contract_ok=1
for package_host in "$PLX_CLAUDE:Codex:sol:/plx:codex" "$PLX_CODEX:Claude:opus:\$plx:claude" "$PLX_ANTIGRAVITY:Codex:sol:\$plx:codex"; do
  package="${package_host%%:*}"
  settings="${package_host#*:}"
  engine="${settings%%:*}"
  settings="${settings#*:}"
  model="${settings%%:*}"
  passthrough="${settings#*:}"
  skill="$package/skills/review/SKILL.md"
  for role in correctness security; do
    grep -Fq "reviewer-$role" "$skill" || review_contract_ok=0
  done
  for token in '--name review' '--text brief=<tmp>/brief.md'; do
    grep -Fq -- "$token" "$skill" || review_contract_ok=0
  done
  grep -Fq "\`$model\`" "$skill" || review_contract_ok=0
  grep -Fq '`sol`' "$skill" && grep -Fq '`opus`' "$skill" || review_contract_ok=0
  grep -Fq "\`$passthrough\`" "$skill" || review_contract_ok=0
done
if [ "$review_contract_ok" -eq 1 ]; then
  _pass "standalone review runs correctness on both models plus security through the review workflow"
else
  _fail "standalone review launch contract drift"
fi


if python3 - "$PLX_ROOT" <<'PY_CONTRACT'
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
errors = []

# These workflows differ only in native invocation, model polarity, and host transport.
# Compare normalized bodies to catch a change shipped to only one host, independently
# of headings, line wrapping, or the particular wording chosen for shared instructions.
for name in ("review", "unknown-unknowns", "grok", "gemini", "devin"):
    bodies = []
    for host in ("claude", "codex"):
        body = (root / f"plugins/{host}/plx/skills/{name}/SKILL.md").read_text().split("---", 2)[2]
        body = re.sub(r"Resolve `<plugin-root>` from this loaded `SKILL.md` path.*?Use (?:the packaged helpers in|its packaged helpers in) `<plugin-root>/bin/`\.", "Use the packaged helpers on PATH.", body, flags=re.S)
        body = re.sub(r"If the host sandbox blocks Claude or Grok network/keychain access,.*?(?:active|transport)\.", "HOST_BOUNDARY", body, flags=re.S)
        body = re.sub(r"For Grok calls,.*?active\.", "HOST_BOUNDARY", body, flags=re.S)
        body = re.sub(r"Launch each lane as its own background (?:Bash|shell) call.*?its `--log`\.", "LAUNCH_RULE", body, flags=re.S)
        body = re.sub(r"(?:Launch|Run) it as one (?:background )?(?:Bash|shell) call.*?(?:sleep|files)\.", "LAUNCH_RULE", body, flags=re.S)
        body = body.replace("<plugin-root>/bin/", "").replace("$plx:", "/plx:")
        body = body.replace(f"--host {host}", "--host HOST")
        opposite = "claude" if host == "codex" else "codex"
        body = body.replace(f"`{opposite}`", "`OPPOSITE`")
        body = body.replace("request_user_input", "AskUserQuestion")
        if name == "review":
            opposite_model, same_model = ("Codex `sol`", "Claude `opus`")[::1 if host == "claude" else -1]
            body = body.replace(opposite_model, "OPPOSITE `MODEL`").replace(same_model, "SAME `MODEL`")
            body = body.replace("`/plx:codex`", "`OPPOSITE_PASSTHROUGH`").replace("`/plx:claude`", "`OPPOSITE_PASSTHROUGH`")
        bodies.append(" ".join(body.split()))
    if bodies[0] != bodies[1]:
        errors.append(f"{name}: host-normalized workflow bodies differ")

for error in errors:
    print(error, file=sys.stderr)
sys.exit(bool(errors))
PY_CONTRACT
then
  _pass "host-normalized workflow parity"
else
  _fail "host workflow parity drift"
fi

# --------------------------------------------------------------------------- #
# Runtime packaging
# --------------------------------------------------------------------------- #

_head "Shared runtime copies"
if python3 -B "$PLX_ROOT/scripts/gen-skills.py" --check >/dev/null; then
  _pass "lane skills match their shared/skills templates on both hosts"
else
  _fail "lane skill drift: edit shared/skills/ and run scripts/gen-skills.py"
fi
if "$PLX_ROOT/scripts/sync-shared.sh" --check >/dev/null; then
  _pass "shared bin/lib/prompts/license copies are current"
else
  _fail "shared runtime drift"
fi

SYNC_TMP="$(mktemp -d "${TMPDIR:-/tmp}/plx-sync-check.XXXXXX")"
trap 'rm -rf "$SYNC_TMP"' EXIT
SYNC_REPO="$SYNC_TMP/repo"
mkdir -p "$SYNC_REPO/scripts" "$SYNC_REPO/plugins/claude/plx" "$SYNC_REPO/plugins/codex/plx" "$SYNC_REPO/plugins/antigravity/plx"
cp -R "$PLX_ROOT/shared" "$SYNC_REPO/shared"
cp "$PLX_ROOT/LICENSE" "$SYNC_REPO/LICENSE"
cp "$PLX_ROOT/scripts/sync-shared.sh" "$SYNC_REPO/scripts/sync-shared.sh"
"$SYNC_REPO/scripts/sync-shared.sh" >/dev/null
printf 'orphan\n' > "$SYNC_REPO/plugins/codex/plx/prompts/orphan.md"
orphan_output="$("$SYNC_REPO/scripts/sync-shared.sh" --check 2>&1)"
orphan_rc=$?
if [ "$orphan_rc" -eq 1 ] && printf '%s\n' "$orphan_output" | grep -q 'orphan: plugins/codex/plx/prompts/orphan.md'; then
  _pass "shared check rejects destination-only files"
else
  _fail "shared check missed a destination-only file"
fi
"$SYNC_REPO/scripts/sync-shared.sh" >/dev/null
if [ ! -e "$SYNC_REPO/plugins/codex/plx/prompts/orphan.md" ]; then
  _pass "shared sync prunes destination-only files"
else
  _fail "shared sync left a destination-only file"
fi

atomic_source="$SYNC_REPO/shared/bin/plx-atomic-probe"
atomic_destination="$SYNC_REPO/plugins/claude/plx/bin/plx-atomic-probe"
printf '%s\n' old > "$atomic_source"
chmod +x "$atomic_source"
"$SYNC_REPO/scripts/sync-shared.sh" >/dev/null
exec 9< "$atomic_destination"
printf '%s\n' new > "$atomic_source"
"$SYNC_REPO/scripts/sync-shared.sh" >/dev/null
old_copy="$(cat <&9)"
exec 9<&-
new_copy="$(cat "$atomic_destination")"
if [ "$old_copy" = old ] && [ "$new_copy" = new ] && [ -x "$atomic_destination" ]; then
  _pass "shared sync atomically replaces files without changing active readers"
else
  _fail "shared sync changed an active reader or lost the executable mode"
fi
rm -f -- "$atomic_source"
"$SYNC_REPO/scripts/sync-shared.sh" >/dev/null

for package in "$PLX_CLAUDE" "$PLX_CODEX" "$PLX_ANTIGRAVITY"; do
  label="$(basename "$(dirname "$package")")"
  for tool in plx-run plx-engine plx-skill; do
    [ -x "$package/bin/$tool" ] && _pass "$label bin/$tool" || _fail "$label bin/$tool"
  done
  for rubric in reviewer-correctness reviewer-security simplify-reuse simplify-simplification simplify-efficiency simplify-altitude; do
    [ -s "$package/prompts/$rubric.md" ] || _fail "$label missing rubric $rubric"
  done
done

if find "$PLX_CLAUDE/skills" "$PLX_CODEX/skills" "$PLX_ANTIGRAVITY/skills" -name SKILL.md \
     -print0 |
     xargs -0 grep -Eqi 'use subagents|spawn (a |an )?subagent'; then
  _fail "a skill instructs open-ended subagent orchestration"
else
  _pass "no skill instructs open-ended subagent orchestration"
fi
if find "$PLX_ROOT/plugins" -type d -name .parallax | grep -q .; then
  _fail "repo-local runtime state exists"
else
  _pass "no .parallax runtime state"
fi
if grep -RE '^[[:space:]]*[^#].*(dangerously-bypass-approvals-and-sandbox|--yolo)' \
  "$PLX_ROOT/shared/bin" "$PLX_ROOT/shared/lib" >/dev/null; then
  _fail "forbidden approvals-and-sandbox bypass in shared runtime"
elif [ "$(grep -RF -- 'danger-full-access' "$PLX_ROOT/shared/bin" "$PLX_ROOT/shared/lib" | wc -l)" -ne 1 ] ||
     [ "$(grep -Fc 'sandbox = "danger-full-access"' "$PLX_ROOT/shared/lib/plx_engine/codex.py")" -ne 1 ] ||
     [ "$(grep -RF -- '--dangerously-skip-permissions' "$PLX_ROOT/shared/bin" "$PLX_ROOT/shared/lib" | wc -l)" -ne 1 ] ||
     [ "$(grep -Fc 'flags += ["--dangerously-skip-permissions"' "$PLX_ROOT/shared/lib/plx_engine/claude.py")" -ne 1 ] ||
     find "$PLX_ROOT/shared/bin" "$PLX_ROOT/shared/lib" -type f ! -name codex.py ! -name claude.py -exec \
       grep -El 'danger-full-access|dangerously-skip-permissions' {} + | grep -q .; then
  _fail "explicit full-access runtime boundary drift"
elif ! grep -Fq -- '"--permission-mode", "dangerous"' "$PLX_ROOT/shared/lib/plx_engine/devin.py" ||
     ! grep -Fq 'Devin requires --mode full-access' "$PLX_ROOT/shared/lib/plx_engine/cli.py" ||
     ! grep -Fq 'elif lane.mode == "full-access":' "$PLX_ROOT/shared/lib/plx_engine/cli.py" ||
     ! grep -Fq 'usage_error("--mode full-access supports only Devin")' "$PLX_ROOT/shared/lib/plx_engine/cli.py"; then
  _fail "Devin full-access transport boundary drift"
else
  _pass "full access is explicit for opposite-host passthroughs and Devin"
fi
if grep -RE '^[[:space:]]*[^#].*rm[[:space:]]+-rf' \
     "$PLX_ROOT/shared/bin" "$PLX_ROOT/shared/lib" "$PLX_ROOT/plugins/claude/plx/bin" \
     "$PLX_ROOT/plugins/claude/plx/lib" "$PLX_ROOT/plugins/claude/plx/skills" \
     "$PLX_ROOT/plugins/codex/plx/bin" "$PLX_ROOT/plugins/codex/plx/lib" \
     "$PLX_ROOT/plugins/codex/plx/skills" "$PLX_ROOT/plugins/antigravity/plx/bin" \
     "$PLX_ROOT/plugins/antigravity/plx/lib" "$PLX_ROOT/plugins/antigravity/plx/skills" >/dev/null; then
  _fail "shipped runtime or skills contain policy-blocked recursive cleanup"
else
  _pass "shipped cleanup avoids recursive rm"
fi
if grep -RE 'mktemp[[:space:]]+-d([^[:alnum:]]|$)' \
     "$PLX_ROOT/plugins" | grep -v 'plx-[[:alnum:]-]*\.XXXXXX' >/dev/null; then
  _fail "a skill creates an unconfined temporary directory"
else
  _pass "skill temporary directories use explicit plx prefixes"
fi

# --------------------------------------------------------------------------- #
# Maintainer helper contracts
# --------------------------------------------------------------------------- #

_head "Maintainer helper contracts"
"$PLX_ROOT/tests/smoke-scripts.sh" codex >/dev/null 2>&1
smoke_rc=$?
if [ "$smoke_rc" -eq 2 ]; then
  _pass "smoke harness rejects positional package selectors"
else
  _fail "smoke harness silently accepted a positional package selector"
fi

explain_output="$("$PLX_ROOT/tests/explain-skill.sh" codex review)"
if printf '%s\n' "$explain_output" | grep -q 'plx-run run' &&
   printf '%s\n' "$explain_output" | grep -q 'reviewer-correctness' &&
   printf '%s\n' "$explain_output" | grep -q 'plx-run finish'; then
  _pass "skill explanation shows the Review launch and trace steps"
else
  _fail "skill explanation omitted the Review launch or trace steps"
fi

summary
