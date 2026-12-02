# 1Password SSH agent
# The agent socket lives in a path containing a space, which some tools
# can't handle. Expose it at ~/.1password/agent.sock (the same path 1Password
# uses on Linux) so ssh config and SSH_AUTH_SOCK can use one space-free path.
# Requires: 1Password → Settings → Developer → "Use the SSH agent".
{ config, ... }:

{
  home.file.".1password/agent.sock".source =
    config.lib.file.mkOutOfStoreSymlink
      "${config.home.homeDirectory}/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock";
}
