from app.services.icd_claml import expand, parse_claml

XML = """<?xml version="1.0"?><ClaML version="2.0.0">
<Modifier code="S04E10_4"><SubClass code=".9"/><SubClass code=".2"/></Modifier>
<ModifierClass code=".9" modifier="S04E10_4"><SuperClass code="S04E10_4"/>
 <Rubric id="a" kind="preferred"><Label xml:lang="en">Without complications</Label></Rubric></ModifierClass>
<ModifierClass code=".2" modifier="S04E10_4"><SuperClass code="S04E10_4"/>
 <Rubric id="b" kind="preferred"><Label xml:lang="en">With renal complications</Label></Rubric></ModifierClass>
<Class code="E11" kind="category"><SuperClass code="E10-E14"/><ModifiedBy code="S04E10_4"/>
 <Rubric id="c" kind="preferred"><Label xml:lang="en">Type 2 diabetes mellitus</Label></Rubric></Class>
<Class code="R07.4" kind="category"><SuperClass code="R07"/>
 <Rubric id="d" kind="preferred"><Label xml:lang="en">Chest pain, unspecified</Label></Rubric></Class>
<Class code="I" kind="chapter"><Rubric id="e" kind="preferred"><Label xml:lang="en">Chapter</Label></Rubric></Class>
</ClaML>"""


def test_parse_and_expand(tmp_path):
    f = tmp_path / "m.xml"
    f.write_text(XML, encoding="utf-8")
    cl, mo, mc = parse_claml(str(f))
    assert cl["R07.4"]["display"] == "Chest pain, unspecified" and cl["I"]["kind"] == "chapter"
    ex = expand(cl, mo, mc)
    assert ex["E11.9"]["display"] == "Type 2 diabetes mellitus, Without complications"
    assert set(ex) == {"E11.9", "E11.2"}