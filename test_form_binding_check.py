import json, subprocess, sys, tempfile, unittest
from pathlib import Path
from form_binding_check import check, ContractError

CONTRACT = {"page":"/notes/7/edit","tools":{
    "save-note":{"form_id":"save","action":"/notes/7/edit","method":"post","fields":["title","body"],"autosubmit":False},
    "archive-note":{"form_id":"archive","action":"/notes/7/archive","method":"post","fields":[],"autosubmit":False}}}
GOOD = '''<form id="save" method="post" toolname="save-note">
<input name="title"><textarea name="body"></textarea><button>Save</button></form>
<form id="archive" action="/notes/7/archive" method="post" toolname="archive-note"><button>Archive</button></form>'''

class CheckTests(unittest.TestCase):
    def errors(self, text, contract=CONTRACT):
        return check(text,contract)["errors"]
    def test_matching_forms(self):
        self.assertEqual(self.errors(GOOD),[])
    def test_swapped_names(self):
        bad=GOOD.replace("save-note","temporary").replace("archive-note","save-note").replace("temporary","archive-note")
        self.assertTrue(self.errors(bad))
    def test_duplicate_tool(self):
        self.assertTrue(self.errors(GOOD.replace("archive-note","save-note")))
    def test_missing_and_unreviewed_tools(self):
        self.assertTrue(self.errors(GOOD.replace('toolname="archive-note"','')))
        self.assertTrue(self.errors(GOOD+'<form toolname="unreviewed"></form>'))
    def test_duplicate_id(self):
        self.assertTrue(self.errors(GOOD+'<div id="save"></div>'))
    def test_field_drift(self):
        self.assertTrue(self.errors(GOOD.replace('name="title"','name="other"')))
    def test_duplicate_field(self):
        self.assertTrue(self.errors(GOOD.replace('<textarea name="body">','<textarea name="title">')))
    def test_wrong_method_or_action(self):
        self.assertTrue(self.errors(GOOD.replace('action="/notes/7/archive"','action="/notes/7/delete"')))
        self.assertTrue(self.errors(GOOD.replace('method="post"','method="get"')))
    def test_relative_default_action(self):
        self.assertEqual(self.errors(GOOD.replace('action="/notes/7/archive"','action="archive"')),[])
    def test_foreign_action_or_base(self):
        self.assertTrue(self.errors(GOOD.replace('action="/notes/7/archive"','action="//example.invalid/archive"')))
        self.assertTrue(self.errors('<base href="/different/">'+GOOD))
    def test_override_and_auto_submit(self):
        self.assertTrue(self.errors(GOOD.replace('<button>Archive','<button formaction="/other">Archive')))
        self.assertTrue(self.errors(GOOD.replace('toolname="archive-note"','toolname="archive-note" toolautosubmit')))
    def test_external_controls_and_hidden_unsupported(self):
        self.assertTrue(self.errors(GOOD+'<input form="save" name="outside">'))
        self.assertTrue(self.errors(GOOD.replace('<input name="title">','<input type="hidden" name="title">')))
    def test_nested_and_unclosed(self):
        self.assertTrue(self.errors(GOOD.replace('</form>','',1)))
        self.assertTrue(self.errors(GOOD.replace('<input name="title">','<form><input name="title">')))
    def test_contract_shape(self):
        with self.assertRaises(ContractError):check(GOOD,{"page":"/","tools":{}})
        with self.assertRaises(ContractError):check(GOOD,{"page":"https://example.invalid","tools":CONTRACT["tools"]})
    def test_comments_ignored_and_disabled_fields(self):
        self.assertEqual(self.errors('<!-- <form toolname="extra"></form> -->'+GOOD.replace('<button>Save','<input name="unused" disabled><button>Save')),[])
    def test_duplicate_attribute_rejected(self):
        self.assertTrue(self.errors(GOOD.replace('id="save"','id="save" id="other"')))
    def test_template_and_disabled_fieldset_unsupported(self):
        self.assertTrue(self.errors('<template>'+GOOD+'</template>'))
        self.assertTrue(self.errors(GOOD.replace('<input name="title">','<fieldset disabled><input name="title"></fieldset>')))
    def test_rcdata_ambiguous_markup(self):
        self.assertTrue(self.errors(GOOD.replace('<textarea name="body">','<textarea name="body"><form toolname="extra">')))
        self.assertTrue(self.errors('<title><form toolname="extra"></form></title>'+GOOD))
    def test_foreign_namespace_and_ancestor_disabled(self):
        self.assertTrue(self.errors('<svg>'+GOOD+'</svg>'))
        self.assertTrue(self.errors('<math>'+GOOD+'</math>'))
        self.assertTrue(self.errors('<fieldset disabled>'+GOOD+'</fieldset>'))
    def test_readonly_and_disabled_override(self):
        self.assertTrue(self.errors(GOOD.replace('name="title"','name="title" readonly')))
        self.assertTrue(self.errors(GOOD.replace('<button>Archive','<button disabled formaction="/other">Archive')))
    def test_inline_handler_and_raw_text_unsupported(self):
        self.assertTrue(self.errors(GOOD.replace('<button>Archive','<button onclick="change()">Archive')))
        self.assertTrue(self.errors('<xmp>'+GOOD+'</xmp>'))
    def test_cli_exit_and_determinism(self):
        script=Path(__file__).with_name("form_binding_check.py")
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp); (p/"page.html").write_text(GOOD); (p/"contract.json").write_text(json.dumps(CONTRACT))
            argv=[sys.executable,str(script),str(p/"page.html"),str(p/"contract.json")]
            a=subprocess.run(argv,capture_output=True,text=True); b=subprocess.run(argv,capture_output=True,text=True)
            self.assertEqual(a.returncode,0); self.assertEqual(a.stdout,b.stdout); self.assertTrue(json.loads(a.stdout)["ok"])
            (p/"page.html").write_text(GOOD.replace("archive-note","save-note"))
            c=subprocess.run(argv,capture_output=True,text=True); self.assertEqual(c.returncode,1)
            (p/"contract.json").write_text("{")
            d=subprocess.run(argv,capture_output=True,text=True); self.assertEqual(d.returncode,2)
if __name__=="__main__": unittest.main()
