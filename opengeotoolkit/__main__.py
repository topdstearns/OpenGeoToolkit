import argparse
import json
from pathlib import Path
from .routes import compare
from .manifest import create, verify


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(prog="opengeotoolkit")
    sub = parser.add_subparsers(dest="cmd",required=True)
    route = sub.add_parser("compare",help="compare two planar JSON arrays of [x,y] points")
    route.add_argument("first"); route.add_argument("second")
    route.add_argument("--samples",type=int,default=32)
    route.add_argument("--allow-reverse",action="store_true")
    manifest = sub.add_parser("manifest",help="hash explicitly selected files")
    manifest.add_argument("root"); manifest.add_argument("files",nargs="+")
    check = sub.add_parser("verify",help="verify a SHA-256 manifest")
    check.add_argument("root"); check.add_argument("manifest")
    args = parser.parse_args()
    try:
        if args.cmd=="compare":
            result=compare(read(args.first),read(args.second),args.samples,args.allow_reverse)
        elif args.cmd=="manifest":
            result=create(args.root,args.files)
        else:
            result=verify(args.root,read(args.manifest))
        print(json.dumps(result,indent=2,allow_nan=False))
        return 1 if args.cmd=="verify" and not result["ok"] else 0
    except (ValueError,TypeError,AttributeError,OSError) as exc:
        parser.exit(2,f"Error: {exc}\n")


if __name__=="__main__":
    raise SystemExit(main())
