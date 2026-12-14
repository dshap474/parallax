#!/usr/bin/env bash
# Exercise the Gemini (Antigravity `agy`) transport flags, permissions, output validation,
# and failures with a fake CLI.
# Usage: bash tests/gemini.sh
set -euo pipefail

# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/plx-gemini-test.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/bin" "$WORK/repo"
printf 'test brief\n' > "$WORK/prompt.md"
cat > "$WORK/bin/agy" <<'FAKE'
#!/usr/bin/env python3
import json, os, pathlib, sys, time
args = sys.argv[1:]
if args == ['models']:
    print('Fetching available models...')
    print('gemini-4-neon-high\tGemini 4 Neon (High)')
    print('gemini-3.8-flash-low\tGemini 3.8 Flash (Low)')
    sys.exit(0)
mode = os.environ['TEST_MODE']
repo = pathlib.Path(os.environ['TEST_REPO']).resolve()
settings = json.loads(args[args.index('--settings') + 1])
perms = settings['permissions']
assert settings['agentMode'] == ''
assert '--print=' in args and '--sandbox' in args and '--disable-slash-commands' in args
assert args[args.index('--input-format') + 1] == 'stream-json'
assert args[args.index('--output-format') + 1] == 'stream-json'
for rule in ('command(*)', 'unsandboxed(*)', 'mcp(*)', 'execute_url(*)', 'read_url(*)'):
    assert rule in perms['deny'], rule
assert ('write_file(*)' in perms['deny']) == (mode == 'ro')
assert (f'write_file({repo})' in perms['allow']) == (mode == 'rw')
assert ('--mode' in args and args[args.index('--mode') + 1] == 'accept-edits') == (mode == 'rw')
assert args[args.index('--model') + 1] == os.environ.get('TEST_MODEL', 'gemini-4-neon')
assert args[args.index('--effort') + 1] == os.environ.get('TEST_EFFORT', 'high')
message = json.loads(sys.stdin.readline())
assert message['event'] == 'user' and 'test brief' in message['message']['content']
assert pathlib.Path.cwd() == repo
case = os.environ.get('TEST_CASE', 'ok')
usage = {'input_tokens': 10, 'output_tokens': 5, 'thinking_tokens': 2, 'cache_read_tokens': 1}
def emit(event, body):
    print(json.dumps({'event': event, event: body}), flush=True)
emit('init', {'model': os.environ.get('TEST_MODEL', 'gemini-4-neon')})
if case == 'auth':
    print('Authentication required. Please visit the URL to log in:', file=sys.stderr, flush=True)
    time.sleep(60)
if case == 'failure':
    print('internal failure', file=sys.stderr)
    sys.exit(1)
if case == 'malformed':
    print('not json')
elif case == 'error':
    emit('result', {'status': 'ERROR', 'response': 'misleading', 'error': 'quota exhausted'})
elif case == 'empty':
    emit('result', {'status': 'SUCCESS', 'response': '',
                    'denied_actions': [{'action': 'write_file'}]})
else:
    emit('result', {'status': 'SUCCESS', 'response': 'Gemini final answer', 'usage': usage,
                    'num_turns': 1})
FAKE
chmod +x "$WORK/bin/agy"
export PATH="$WORK/bin:$PATH" TEST_REPO="$WORK/repo"

# --------------------------------------------------------------------------- #
# Packaged transport contracts
# --------------------------------------------------------------------------- #

for host in claude codex antigravity; do
  engine="$ROOT/plugins/$host/plx/bin/plx-engine"
  for mode in ro rw; do
    TEST_MODE="$mode" "$engine" --engine gemini --mode "$mode" --repo "$WORK/repo" \
      --prompt-file "$WORK/prompt.md" --rubric reviewer-correctness \
      --out "$WORK/answer.out.md" --log "$WORK/answer.log" > /dev/null
    grep -qx 'Gemini final answer' "$WORK/answer.out.md"
    grep -q '"reasoning_tokens": 2' "$WORK/answer.usage.json"
  done
  TEST_MODE=ro TEST_MODEL=gemini-3.8-flash TEST_EFFORT=low "$engine" --engine gemini --mode ro \
    --repo "$WORK/repo" --prompt-file "$WORK/prompt.md" --model gemini-3.8-flash --effort low \
    --stdout | grep -qx 'Gemini final answer'
  for case in malformed empty error failure auth; do
    expected=1
    [ "$case" = auth ] && expected=3
    rc=0
    TEST_MODE=ro TEST_CASE="$case" "$engine" --engine gemini --mode ro --repo "$WORK/repo" \
      --prompt-file "$WORK/prompt.md" --stdout > "$WORK/answer" 2> "$WORK/error" || rc=$?
    [ "$rc" -eq "$expected" ] && [ ! -s "$WORK/answer" ]
  done
  grep -q 'denied actions: write_file' <(TEST_MODE=ro TEST_CASE=empty "$engine" --engine gemini \
    --mode ro --repo "$WORK/repo" --prompt-file "$WORK/prompt.md" --stdout 2>&1 || true)
  for args in '--mode full-access' '--codex-passthrough-full-access'; do
    rc=0
    # Deliberate splitting of constant test arguments.
    TEST_MODE=ro "$engine" --engine gemini --mode ro --repo "$WORK/repo" \
      --prompt-file "$WORK/prompt.md" --stdout $args > "$WORK/answer" 2>&1 || rc=$?
    [ "$rc" -eq 2 ]
  done
  echo "$host Gemini transport contracts passed"
done
