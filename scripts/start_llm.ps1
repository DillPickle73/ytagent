<#
.SYNOPSIS
    Start the LM Studio LLM backend headlessly for YTAgent.

.DESCRIPTION
    Starts LM Studio's OpenAI-compatible server (default :1234) via the `lms`
    CLI and loads the configured model into VRAM. Use this for unattended /
    scripted runs instead of opening the LM Studio GUI.

    Why LM Studio and not raw llama-server? Week 2 benchmarking on this RTX
    5060 Ti (Blackwell) found LM Studio's tuned cuda12 engine runs ~1.6x faster
    than the public llama.cpp llama-server builds, whose Blackwell SM120 kernels
    are immature. The pipeline frees VRAM between LLM and video stages with
    `lms unload` (see ytagent/tools/vram.py).
#>
param(
    [string]$Model = "google/gemma-4-26b-a4b",
    [int]$Port = 1234
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command lms -ErrorAction SilentlyContinue)) {
    throw "`lms` CLI not on PATH. Install LM Studio and run `lms bootstrap` first."
}

Write-Host "Starting LM Studio server on port $Port ..."
& lms server start --port $Port

Write-Host "Loading model '$Model' ..."
& lms load $Model

Write-Host "Ready. OpenAI-compatible endpoint: http://localhost:$Port/v1"
