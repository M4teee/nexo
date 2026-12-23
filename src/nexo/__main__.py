import sys

if sys.version_info < (3, 11):  # before any other import: they need 3.11 too. Installed copies are checked by pip.
    sys.exit("Nexo needs Python 3.11 or newer; this is {}.{} ({}). Run the same command with a newer one, for example "
             "python3.13, or install it from https://www.python.org/downloads/".format(*sys.version_info[:2], sys.executable))

from .cli import main  # noqa: E402

raise SystemExit(main())
