<#
.SYNOPSIS
    Launch llama-server (llama.cpp) for the YTAgent LLM backend.

.DESCRIPTION
    Replaces LM Studio as the OpenAI-compatible LLM server. Flags follow the
    Week 2 "Local LLM Serving" research doc: --swa-full fixes the Gemma 4 SWA
    cache-reuse bug, --cache-reuse 256 reuses the shared system-prompt prefix,
    --parallel 3 lets the orchestrator overlap independent calls, --n-cpu-moe 4
    offloads inactive expert layers to CPU to free VRAM for KV cache.

    Serves on 127.0.0.1:8080 so it does not collide with LM Studio (1234).
#>
param(
    [string]$Model = "$env:USERPROFILE\.lmstudio\models\lmstudio-community\gemma-4-26B-A4B-it-GGUF\gemma-4-26B-A4B-it-Q4_K_M.gguf",
    [int]$Port = 8080,
    [int]$Ctx = 32768
)

$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$server = Join-Path $repoRoot ".deps\llama.cpp\llama-server.exe"

if (-not (Test-Path $server)) {
    throw "llama-server.exe not found at $server. Run the Phase 10A download first."
}
if (-not (Test-Path $Model)) {
    throw "Model GGUF not found at $Model"
}

& $server `
    -m $Model `
    --host 127.0.0.1 --port $Port `
    -c $Ctx `
    --swa-full `
    -fa on `
    --cache-reuse 256 `
    --parallel 3 `
    -ngl 99 `
    --n-cpu-moe 4
