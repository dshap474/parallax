#!/usr/bin/env bash
# Helpers for the BEHAVIORAL smoke suite (tests/smoke/).
# tests/lib.sh is the static/model-free harness; this adds the bits the behavioral
# suite needs: fixture resolution, a per-run log dir, a cross-layer summary table,
# and a cached engine-auth gate. Source AFTER computing your own dir.
# Bash 3.2 safe (no associative arrays, no mapfile).

# --------------------------------------------------------------------------- #
# Fixtures, output, and authentication gates
# --------------------------------------------------------------------------- #

. "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/lib.sh"
SMOKE_DIR="$PLX_ROOT/tests/smoke"
# Real-model smoke runs still trace (when capture is on), tagged so analysis can drop them.
export PLX_TRACE_CALLER="${PLX_TRACE_CALLER:-smoke}"

# fixture_dir <name> -> absolute source dir for that fixture.
fixture_dir() {
  case "$1" in
    calc) printf '%s\n' "$PLX_ROOT/tests/fixture" ;;
    redundant) printf '%s\n' "$SMOKE_DIR/fixtures/redundant" ;;
    *) echo "unknown fixture: $1" >&2; return 2 ;;
  esac
}

# smoke_run_dir -> the timestamped log dir for this run. If run-smoke.sh already
# created one (PLX_SMOKE_RUNDIR), reuse it so both layers share a dir.
smoke_run_dir() {
  if [ -n "${PLX_SMOKE_RUNDIR:-}" ]; then mkdir -p "$PLX_SMOKE_RUNDIR"; printf '%s\n' "$PLX_SMOKE_RUNDIR"; return; fi
  local d; d="$(mktemp -d "${TMPDIR:-/tmp}/plx-smoke.XXXXXX")"; mkdir -p "$d"; printf '%s\n' "$d"
}

# smoke_summary_row <rundir> <layer> <item> <verdict> <note>
smoke_summary_row() {
  local f="$1/summary.md"
  [ -f "$f" ] || printf '# Parallax smoke run\n\n| Layer | Item | Verdict | Note |\n|---|---|---|---|\n' > "$f"
  printf '| %s | %s | %s | %s |\n' "$2" "$3" "$4" "$5" >> "$f"
}

# engine_ok <engine> -> 0 if a one-line real prompt succeeds (cached per process).
ENGINE_OK=""; ENGINE_NO=""
engine_ok() {
  case " $ENGINE_OK " in *" $1 "*) return 0 ;; esac
  case " $ENGINE_NO " in *" $1 "*) return 1 ;; esac
  local r mode=ro rc=0; r="$(make_tmp_repo)"
  [ "$1" = devin ] && mode=full-access
  printf 'Reply with OK.\n' > "$r.prompt"
  "$PLUGIN_ROOT/bin/plx-engine" --engine "$1" --mode "$mode" --repo "$r" \
    --prompt-file "$r.prompt" --stdout >/dev/null 2>&1 || rc=1
  rm -rf "$r" "$r.prompt"
  if [ "$rc" -eq 0 ]; then ENGINE_OK="$ENGINE_OK $1"; return 0; fi
  ENGINE_NO="$ENGINE_NO $1"; return 1
}
