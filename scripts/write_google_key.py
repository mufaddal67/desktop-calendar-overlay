"""Write src/integrations/_google_key.py from the environment.

The release workflow runs this with the repository secrets GOOGLE_CLIENT_ID
and GOOGLE_CLIENT_SECRET. The file is ignored by git, so the key never lands
in the public source. Run it by hand before a local build:

    GOOGLE_CLIENT_ID=... GOOGLE_CLIENT_SECRET=... python scripts/write_google_key.py

With --require it fails when the values are missing (used for tagged
releases, so a release can never ship without Google sign-in).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "src", "integrations", "_google_key.py")


def main():
    cid = (os.environ.get("GOOGLE_CLIENT_ID") or "").strip()
    secret = (os.environ.get("GOOGLE_CLIENT_SECRET") or "").strip()
    if not cid or not secret:
        msg = ("GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are not set. Add them "
               "under Settings > Secrets and variables > Actions in the "
               "GitHub repository. Google sign-in will not work in this build.")
        if "--require" in sys.argv:
            print("::error::" + msg)
            return 1
        print("::warning::" + msg)
        return 0
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("# Written by scripts/write_google_key.py at build time. "
                "Never commit this file.\n")
        f.write("CLIENT_ID = {!r}\nCLIENT_SECRET = {!r}\n".format(cid, secret))
    print("Google key written for this build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
