# Windows equivalent of `make check`, for machines without make.
$ErrorActionPreference = "Stop"
uv run --locked ruff check .;          if ($LASTEXITCODE) { exit $LASTEXITCODE }
uv run --locked ruff format --check .; if ($LASTEXITCODE) { exit $LASTEXITCODE }
uv run --locked pytest;                if ($LASTEXITCODE) { exit $LASTEXITCODE }
