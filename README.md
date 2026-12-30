# form-binding-check

A tiny, dependency-free Python command-line check for declarative WebMCP form bindings in static, rendered HTML. It compares actual annotations against an **independently reviewed** contract of tool names, stable form identifiers, HTTP targets, methods, named controls and autosubmit policy.

A page can contain several legitimate forms. It is easy for a generated or hand-edited annotation to attach an intended archive tool to a save form instead. Both annotations can look syntactically valid; a reviewed identity contract makes the mismatch testable before release.

This checker does not run tools or submit requests. It is a small CI assertion, not a security scanner or a replacement for WebMCP, browsers, existing code generators, server authorization or end-to-end tests.

## Quick start

Python 3.10+; no installation or network required.

    python form_binding_check.py examples/good.html examples/contract.json
    python form_binding_check.py examples/swapped.html examples/contract.json
    python -m unittest -v

The first exits 0; the deliberately swapped fixture exits 1 with deterministic JSON errors. Invalid contract, oversized/unreadable input or malformed JSON exits 2. Both input files must be local UTF-8 files, at most 2 MiB each. The program does not execute scripts, initiate network requests, alter files or read a browser session.

## Contract

The JSON file has exactly two top-level keys:

- **page:** same-origin absolute path representing where the HTML was rendered.
- **tools:** mapping from each reviewed tool name to the following required fields:
  - **form_id:** explicit unique HTML id, independently selected by the publisher.
  - **action:** expected same-origin absolute target path (including any expected query).
  - **method:** lowercase get or post.
  - **fields:** exact set of enabled, simple named input/textarea controls expected.
  - **autosubmit:** boolean indicating whether the toolautosubmit attribute is intended to be present.

See [contract example](examples/contract.json). Require explicit reviewed id rather than matching the first form or merely matching a label. A form's missing action resolves to the supplied page path, and missing method defaults to get. Relative action paths resolve against page. The contract should be reviewed against application routes and intended effects, **not generated from the exact HTML being checked**.

The checker rejects duplicate/missing or unexpected tool annotations, duplicate relevant ids, wrong method/action/control set/autosubmit, ambiguous duplicate fields, foreign targets, submitter overrides, explicit external form associations, unsupported named controls (including hidden/password/file/radio/checkbox/select), inline control/form event handlers, ancestor disabled fieldsets, foreign SVG/MathML markup, markup-like text in textarea/title, and a few other ambiguous structures. These conservative checks can also reject harmless HTML. Its supported subset is intentionally narrow. It reports unsupported conditions rather than inferring meanings or silently guessing.

## Why this check exists

Declarative tools attach metadata to real forms, as described in the [WebMCP declarative API explainer](https://github.com/webmachinelearning/webmcp/blob/main/declarative-api-explainer.md). Existing tools such as [WebMCP Stack](https://github.com/SouravInsights/webmcp-stack) can generate these declarations. Independently reviewed form identity is useful alongside those generators and native application tests, particularly when two forms share one page.

The examples here are original synthetic notes forms. They are not tests of a production site or a claim of an upstream vulnerability. No upstream source or generated upstream code is included.

## Limitations

- Uses Python's HTMLParser, not a browser tree builder. Feed static, rendered HTML snapshots in the supported subset. Use an independent browser/runtime comparison before release; the checker is not a general fail-closed browser verifier. Malformed HTML, template languages, dynamic DOMs, JavaScript, frames, shadow DOM, complex forms, disabled fieldsets and conditional controls require browser-aware checks. Passing does **not** prove the browser will expose the same schema or invoke the same effect.
- Checks a small set of explicit attributes and control names, not field value constraints, labels, validation behavior, CSS visibility, form data serialization, authentication, authorization, session changes, freshness, idempotency, concurrency, server effects or access policy. Scripts may alter a form after the snapshot; compare against a real rendered DOM and test native and tool behavior separately.
- URLs are restricted to local relative/absolute path syntax, not full URLs. Browser-specific normalization, proxies, form-associated elements and alternate media types are outside scope.
- A checked autosubmit flag is not an endorsement to enable it. Review mutations, especially destructive operations, and enforce preconditions on the server.
- Does not check every detail of the evolving WebMCP proposal. The checked annotation names correspond to the chosen declarative form syntax; consult the [official WebMCP declarative explainer](https://github.com/webmachinelearning/webmcp/blob/main/declarative-api-explainer.md).
- No claimed novelty, certification, security guarantee or production accuracy metric. Strong existing selector, contract and effect tests remain important.

License: [MIT](LICENSE).
