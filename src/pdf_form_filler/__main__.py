"""Allow ``python -m pdf_form_filler``."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
