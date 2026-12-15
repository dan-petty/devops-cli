#!/usr/bin/env bash
# Shared container, size, and PID 1 orphan-reaping smoke checks for service, runner, and
# mcp-server images (#7330). Used by both .github/actions/image-smoke/action.yml (releases)
# and .github/workflows/image.yml (pull requests via dan-petty/github-workflows).
set -euo pipefail

: "${TARGET:?TARGET is required}"
: "${IMAGE_REF:?IMAGE_REF is required}"

case "$TARGET" in
  service)
    trap 'docker rm -f svc >/dev/null 2>&1 || true' EXIT
    docker run -d --name svc --read-only --tmpfs /tmp --tmpfs /home/devops:mode=1777 --cap-drop ALL --security-opt no-new-privileges -p 8000:8000 "$IMAGE_REF"
    curl -fsS --max-time 5 --retry 10 --retry-connrefused --retry-all-errors --retry-delay 1 http://127.0.0.1:8000/healthz
    docker stop svc && docker rm svc
    docker run --rm --read-only --tmpfs /tmp --tmpfs /home/devops:mode=1777 --cap-drop ALL --security-opt no-new-privileges --entrypoint python "$IMAGE_REF" -c "import getpass, numpy, pathlib, pytrec_eval, subprocess; from devops_cli.config.settings import load_settings; from devops_cli.core.process import run_subprocess; from devops_cli.output.file_writer import write_text_file; write_text_file(load_settings().data.dir / 'probe.txt', 'ok'); repo = pathlib.Path.home() / 'probe'; subprocess.run(['git', 'init', '-q', str(repo)], check=True); assert run_subprocess(['git', 'status', '--porcelain'], cwd=repo).returncode == 0; assert getpass.getuser() == 'devops'"
    ;;
  runner)
    docker run --rm "$IMAGE_REF" --version
    size=$(docker image inspect "$IMAGE_REF" --format '{{.Size}}')
    if [ "$size" -gt 7000000000 ]; then
      echo "The runner image is $size bytes, over the bound of 7000000000."
      exit 1
    fi
    docker run --rm --read-only --tmpfs /tmp --tmpfs /home/devops:mode=1777 --cap-drop ALL --security-opt no-new-privileges --entrypoint python "$IMAGE_REF" -c "import getpass, pathlib, subprocess; from devops_cli.config.settings import load_settings; from devops_cli.core.process import run_subprocess; from devops_cli.output.file_writer import write_text_file; write_text_file(load_settings().data.dir / 'probe.txt', 'ok'); repo = pathlib.Path.home() / 'probe'; subprocess.run(['git', 'init', '-q', str(repo)], check=True); assert run_subprocess(['git', 'status', '--porcelain'], cwd=repo).returncode == 0; assert getpass.getuser() == 'devops'"
    docker run --rm --read-only --tmpfs /tmp --tmpfs /home/devops:mode=1777,exec,size=3g -v "$PWD:/checkout:ro" --cap-drop ALL --security-opt no-new-privileges --entrypoint sh "$IMAGE_REF" -c 'mkdir /home/devops/project && tar -C /checkout --exclude=./.git --exclude=./.venv --exclude=./node_modules -cf - . | tar -C /home/devops/project -xf - && cd /home/devops/project && UV_MALWARE_CHECK=1 uv sync --locked --group dev && uv run ruff --version && uv run pytest --version && uv run mypy --version'
    ;;
  mcp-server)
    docker run --rm "$IMAGE_REF" --version
    size=$(docker image inspect "$IMAGE_REF" --format '{{.Size}}')
    if [ "$size" -gt 3000000000 ]; then
      echo "The mcp-server image is $size bytes, over the bound of 3000000000."
      exit 1
    fi
    ;;
  *)
    echo "Unknown image-smoke target: $TARGET" >&2
    exit 1
    ;;
esac

# PID 1 of the container reaps each orphan of a command. With `devops` as PID 1, the orphans
# stayed zombies until the pod reached its process limit (#8054, #8405).
init=$(docker image inspect "$IMAGE_REF" --format '{{index .Config.Entrypoint 0}}')
if ! docker run --rm --entrypoint "$init" "$IMAGE_REF" -- sh -c '(sleep 0.2 &); sleep 1; ! grep -ls "^State:[[:space:]]*Z" /proc/[0-9]*/status'; then
  echo "::error::PID 1 of the image ($init) did not run the command, or left an orphan as a zombie."
  exit 1
fi
