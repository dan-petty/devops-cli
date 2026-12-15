variable "GITHUB_REPOSITORY" {
  default = ""
}

target "service" {
  context         = "."
  dockerfile      = "Dockerfile"
  target          = "service"
  tags            = ["devops-cli-service:local"]
  no-cache-filter = ["service"]
  cache-from      = GITHUB_REPOSITORY != "" ? ["type=registry,ref=ghcr.io/${GITHUB_REPOSITORY}/service:buildcache"] : []
}

target "runner" {
  context    = "."
  dockerfile = "Dockerfile"
  target     = "runner"
  tags       = ["devops-cli-runner:local"]
  cache-from = GITHUB_REPOSITORY != "" ? ["type=registry,ref=ghcr.io/${GITHUB_REPOSITORY}/runner:buildcache"] : []
}

target "mcp-server" {
  context         = "."
  dockerfile      = "Dockerfile"
  target          = "mcp-server"
  tags            = ["devops-cli-mcp-server:local"]
  no-cache-filter = ["mcp-server"]
  cache-from      = GITHUB_REPOSITORY != "" ? ["type=registry,ref=ghcr.io/${GITHUB_REPOSITORY}/mcp-server:buildcache"] : []
}
