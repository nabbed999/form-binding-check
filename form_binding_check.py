#!/usr/bin/env python3
"""Scoped offline contract check for static declarative WebMCP form bindings."""
import argparse
import json
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

MAX_BYTES = 2 * 1024 * 1024
FIELD_TAGS = {"input", "textarea", "select", "button"}
SUBMIT_OVERRIDES = {"formaction", "formmethod", "formenctype", "formtarget", "formnovalidate"}


class ContractError(ValueError):
    """Invalid checker configuration, rather than a binding mismatch."""


def local_path(value):
    if not isinstance(value, str) or not value.startswith("/") or value.startswith("//"):
        raise ContractError("expected a same-origin absolute path")
    if any(ch.isspace() or ord(ch) < 32 for ch in value) or "\\" in value or "#" in value:
        raise ContractError("unsafe or ambiguous path syntax")
    parsed = urlsplit(value)
    if parsed.scheme or parsed.netloc:
        raise ContractError("external URL not supported")
    return value


def resolve_action(page, raw):
    if raw is None or raw == "":
        return page
    if any(ch.isspace() or ord(ch) < 32 for ch in raw) or "\\" in raw or "#" in raw:
        raise ContractError("ambiguous form action syntax")
    parsed = urlsplit(raw)
    if parsed.scheme or parsed.netloc or raw.startswith("//"):
        raise ContractError("external form action not supported")
    return local_path(urljoin(page,raw))


def valid_name(value):
    return isinstance(value,str) and bool(value) and not any(c.isspace() or ord(c)<32 for c in value)


def validate_contract(data):
    if not isinstance(data, dict) or set(data) != {"page","tools"}:
        raise ContractError("contract requires exactly page and tools")
    page = local_path(data["page"])
    tools = data["tools"]
    if not isinstance(tools, dict) or not tools:
        raise ContractError("tools must be a nonempty object")
    form_ids = []
    for name, spec in tools.items():
        if not valid_name(name) or not isinstance(spec,dict):
            raise ContractError("invalid tool name or specification")
        if set(spec) != {"form_id","action","method","fields","autosubmit"}:
            raise ContractError("each tool requires form_id, action, method, fields, autosubmit")
        if not valid_name(spec["form_id"]):
            raise ContractError("form_id must be a nonempty identifier")
        form_ids.append(spec["form_id"])
        local_path(spec["action"])
        if spec["method"] not in ("get","post"):
            raise ContractError("method must be get or post")
        if type(spec["autosubmit"]) is not bool:
            raise ContractError("autosubmit must be boolean")
        fields = spec["fields"]
        if not isinstance(fields,list) or not all(valid_name(x) for x in fields) or len(set(fields))!=len(fields):
            raise ContractError("fields must be a list of unique nonempty names")
    if len(set(form_ids)) != len(form_ids):
        raise ContractError("one reviewed tool per form_id")
    return page, tools


class Document(HTMLParser):
    """Conservative subset parser; deliberately not a browser HTML tree builder."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.forms=[]
        self.current=None
        self.errors=[]
        self.ids=Counter()
        self.rcdata=None

    def handle_starttag(self,tag,pairs):
        attrs=dict(pairs)
        line,_=self.getpos()
        def err(msg):
            self.errors.append(f"line {line}: {msg}")
        if self.rcdata is not None:
            err("markup-like content inside textarea/title requires browser-aware check")
            return
        if tag in {"textarea","title"}:
            self.rcdata=tag
        if len(attrs)!=len(pairs):
            err("duplicate attribute")
        if attrs.get("id"):
            self.ids[attrs["id"]]+=1
        if tag in {"base","template","noscript","svg","math","xmp","plaintext","iframe","noembed","noframes"}:
            err(f"{tag} element requires a browser-aware check")
        if tag=="form":
            if self.current is not None:
                err("nested form")
            self.current={"attrs":attrs,"fields":[],"line":line,"errors":[]}
            self.forms.append(self.current)
            if any(k in attrs for k in ("target","enctype","novalidate")) or any(k.startswith("on") for k in attrs):
                self.current["errors"].append("unsupported form target/handler/encoding/validation override")
        elif tag=="fieldset" and "disabled" in attrs:
            err("disabled fieldset requires browser-aware check")
        elif tag in FIELD_TAGS:
            if "form" in attrs:
                err("explicit form association requires browser-aware check")
            if self.current is None:return
            if not self.current["attrs"].get("toolname"):return
            if any(k in attrs for k in SUBMIT_OVERRIDES) or any(k.startswith("on") for k in attrs):
                self.current["errors"].append("submitter override")
            if "disabled" in attrs:return
            name=attrs.get("name")
            if not name:return
            if not valid_name(name):
                self.current["errors"].append("invalid field name")
            if tag not in ("input","textarea") or (tag=="input" and (attrs.get("type") or "text").lower() not in {"text","email","url","tel","number","search"}):
                self.current["errors"].append("unsupported named control type")
            if "readonly" in attrs:
                self.current["errors"].append("readonly field requires browser-aware check")
            self.current["fields"].append(name)

    def handle_data(self,data):
        if self.rcdata is not None and "<" in data:
            self.errors.append("markup-like text in textarea/title requires browser-aware check")

    def handle_endtag(self,tag):
        if self.rcdata is not None:
            if tag==self.rcdata:
                self.rcdata=None
            else:
                self.errors.append("markup-like closing tag in textarea/title requires browser-aware check")
            return
        if tag=="form":
            if self.current is None:self.errors.append("unmatched form end tag")
            self.current=None

    def handle_startendtag(self,tag,attrs):
        # HTML does not close non-void form/textarea by a slash.
        if tag=="form":
            self.errors.append("self-closing form is ambiguous")
        self.handle_starttag(tag,attrs)


def check(document, contract):
    """Return deterministic JSON-compatible findings; never fetch/submit forms."""
    page,tools=validate_contract(contract)
    if not isinstance(document,str):
        raise ContractError("document must be HTML text")
    parser=Document()
    parser.feed(document)
    parser.close()
    errors=list(parser.errors)
    if parser.current is not None:errors.append("unclosed form")
    if parser.rcdata is not None:errors.append("unclosed textarea/title")
    named={}
    for f in parser.forms:
        a=f["attrs"]
        if "toolname" not in a:continue
        name=a["toolname"]
        if not valid_name(name):
            errors.append(f"line {f['line']}: empty or invalid toolname")
            continue
        named.setdefault(name,[]).append(f)
    for name in sorted(set(named)-set(tools)):
        errors.append(f"{name}: unreviewed tool")
    for name,spec in sorted(tools.items()):
        fs=named.get(name,[])
        if len(fs)!=1:
            errors.append(f"{name}: expected exactly one annotated form, found {len(fs)}")
            continue
        f=fs[0];a=f["attrs"]
        errors.extend(f"{name}: {err}" for err in f["errors"])
        if a.get("id")!=spec["form_id"]:
            errors.append(f"{name}: form id mismatch")
        if parser.ids[spec["form_id"]]!=1:
            errors.append(f"{name}: reviewed form id missing or nonunique")
        try:
            if resolve_action(page,a.get("action"))!=spec["action"]:
                errors.append(f"{name}: action mismatch")
        except ContractError as exc: errors.append(f"{name}: {exc}")
        if (a.get("method") or "get").lower()!=spec["method"]:
            errors.append(f"{name}: method mismatch")
        if len(set(f["fields"]))!=len(f["fields"]):
            errors.append(f"{name}: duplicate control name")
        if sorted(f["fields"])!=sorted(spec["fields"]):
            errors.append(f"{name}: control-name set mismatch")
        if ("toolautosubmit" in a)!=spec["autosubmit"]:
            errors.append(f"{name}: autosubmit mismatch")
    return {"ok":not errors,"checked_tools":len(tools),"errors":errors}


def unique_keys(items):
    out={}
    for key,value in items:
        if key in out:raise ContractError("duplicate JSON key")
        out[key]=value
    return out


def bounded_read(path):
    with Path(path).open("rb") as fp:
        data=fp.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:raise ContractError("input exceeds 2 MiB limit")
    return data.decode("utf-8")


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("html",help="local static rendered HTML snapshot (UTF-8)")
    cli.add_argument("contract",help="reviewed local JSON contract (UTF-8)")
    args=cli.parse_args(argv)
    try:
        document=bounded_read(args.html)
        contract=json.loads(bounded_read(args.contract),object_pairs_hook=unique_keys)
        result=check(document,contract)
    except (OSError, UnicodeError, ValueError) as exc:
        print(json.dumps({"ok":False,"error":str(exc)},sort_keys=True))
        return 2
    print(json.dumps(result,sort_keys=True))
    return 0 if result["ok"] else 1


if __name__=="__main__":
    raise SystemExit(main())
