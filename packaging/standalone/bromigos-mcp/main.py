"""The standalone bromigos-mcp (README.md): bin/bromigos-mcp with everything it needs inside, for a computer
without bromigOS. build.sh makes it with PyInstaller; bin/bromigos-mcp comes in as the module bromigos_mcp_program."""
import sys

import truststore

# The computer's own trust store (a Mac's keychain, a lab's CA in it included): a build carries no certificates.
truststore.inject_into_ssl()

import bromigos_delegate  # noqa: E402
import bromigos_mcp_program  # noqa: E402
from bromigos_mcp_version import VERSION  # noqa: E402

bromigos_delegate.CONNECT = "bromigos-mcp connect"
bromigos_delegate.DISCONNECT = "bromigos-mcp disconnect"

if __name__ == "__main__":
    if sys.argv[1:] == ["--version"]:
        print(f"bromigos-mcp {VERSION}")
        sys.exit(0)
    sys.exit(bromigos_mcp_program.main(sys.argv[1:]))
