# Pin llama.cpp to the right cores and set its thread count for every login shell
# (see llama-tune --help). Tools started by services use "llama-tune run".
if command -v llama-tune >/dev/null 2>&1; then
	eval "$(llama-tune --env)"
fi
