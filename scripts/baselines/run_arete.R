# Run one PDF or text with CRAN arete from the repository root.
# The 20-PDF benchmark invokes this same script for each input.

env_lines <- readLines(".env", warn = FALSE)
get_env_val <- function(name) {
  line <- env_lines[grepl(paste0("^", name, "="), env_lines)]
  if (length(line) != 1) return("")
  sub(paste0("^", name, "="), "", line[1])
}

key <- trimws(get_env_val("AIR_OUTER_API_KEY"))
model <- trimws(get_env_val("AIR_OUTER_MODEL"))
if (!nzchar(key)) stop("AIR_OUTER_API_KEY not found in .env")
if (!nzchar(model)) stop("AIR_OUTER_MODEL not found in .env")

base_url <- Sys.getenv("ARETE_BASE_URL", unset = "https://co.air-outer.com/v1")
Sys.setenv(ARETE_REASONING_EFFORT = Sys.getenv("ARETE_REASONING_EFFORT", unset = ""))
Sys.setenv(ARETE_MAX_TOKENS = Sys.getenv("ARETE_MAX_TOKENS", unset = "16000"))
Sys.setenv(OPENAI_API_KEY = key)
Sys.setenv(OPENAI_BASE_URL = base_url)

input <- Sys.getenv("ARETE_INPUT", unset = "")
out_dir <- Sys.getenv("ARETE_OUT_DIR", unset = "")
if (!nzchar(input) || !nzchar(out_dir)) stop("ARETE_INPUT and ARETE_OUT_DIR are required")

usage_path <- Sys.getenv("ARETE_USAGE_PATH", unset = file.path(out_dir, "usage.jsonl"))
Sys.setenv(ARETE_USAGE_PATH = usage_path)
dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

venv_path <- Sys.getenv("ARETE_VENV", unset = ".cache/arete_venv")
venv <- normalizePath(venv_path, mustWork = TRUE)
reticulate::use_virtualenv(venv, required = TRUE)
reticulate::py_run_string("import openai, pandas, numpy, tiktoken")
library(arete)

t0 <- proc.time()[["elapsed"]]
result <- tryCatch(
  arete::get_geodata(
    path = input,
    user_key = list(key = key, premium = TRUE),
    service = "GPT",
    model = model,
    outpath = out_dir,
    outliers = FALSE,
    verbose = FALSE
  ),
  error = function(e) {
    elapsed <- proc.time()[["elapsed"]] - t0
    meta <- list(
      run_at = format(Sys.time(), "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"),
      system = "arete",
      package_version = as.character(packageVersion("arete")),
      model = model,
      endpoint = base_url,
      max_tokens = as.integer(Sys.getenv("ARETE_MAX_TOKENS")),
      reasoning_effort = Sys.getenv("ARETE_REASONING_EFFORT"),
      input = input,
      status = "error",
      error = conditionMessage(e),
      output_records = 0L,
      elapsed_s = round(elapsed, 2)
    )
    jsonlite::write_json(meta, file.path(out_dir, "run_metadata.json"), auto_unbox = TRUE, pretty = TRUE, null = "null")
    message("ARETE ERROR: ", conditionMessage(e))
    quit(status = 0)
  }
)

elapsed <- proc.time()[["elapsed"]] - t0

if (is.null(result)) {
  meta <- list(
    run_at = format(Sys.time(), "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"),
    system = "arete",
    package_version = as.character(packageVersion("arete")),
    model = model,
    endpoint = base_url,
    max_tokens = as.integer(Sys.getenv("ARETE_MAX_TOKENS")),
    reasoning_effort = Sys.getenv("ARETE_REASONING_EFFORT"),
    input = input,
    status = "null_result",
    error = "arete returned NULL",
    output_records = 0L,
    elapsed_s = round(elapsed, 2)
  )
  jsonlite::write_json(meta, file.path(out_dir, "run_metadata.json"), auto_unbox = TRUE, pretty = TRUE, null = "null")
  quit(status = 0)
}

output_csv <- file.path(out_dir, "arete_output.csv")
write.csv(result, output_csv, row.names = FALSE)
metadata <- list(
  run_at = format(Sys.time(), "%Y-%m-%dT%H:%M:%SZ", tz = "UTC"),
  system = "arete",
  package_version = as.character(packageVersion("arete")),
  model = model,
  endpoint = base_url,
  temperature = 0.2,
  max_tokens = as.integer(Sys.getenv("ARETE_MAX_TOKENS")),
  reasoning_effort = Sys.getenv("ARETE_REASONING_EFFORT"),
  input = input,
  output_csv = output_csv,
  output_records = nrow(result),
  status = "ok",
  error = NULL,
  usage_log = usage_path,
  elapsed_s = round(elapsed, 2)
)
jsonlite::write_json(metadata, file.path(out_dir, "run_metadata.json"), auto_unbox = TRUE, pretty = TRUE, null = "null")
cat("Wrote", output_csv, "rows=", nrow(result), "elapsed=", round(elapsed, 1), "s\n")
