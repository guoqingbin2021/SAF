"""Supplied factories. Scalar values stand in for complex framework objects where specified."""
import importlib
cases={
'DocumentModelManager':('bokeh.document.models','_models'),
'math':('docutils.utils.math.latex2mathml','attributes'),
'OptionsDict':('markdown_it.utils','_options'),
'Spines':('matplotlib.spines','_dict'),
'State':('starlette.datastructures','_state'),
'CommentValue':('toml.decoder','val'),
'_DialectArgDict':('sqlalchemy.sql.base','_non_defaults'),
'Properties':('sqlalchemy.util._collections','_data'),
'NodeKeywords':('_pytest.mark.structures','_markers'),
'_MixinDictScrapyItemAdapter':('itemadapter.adapter','item'),
'ScopedDict':('torch._inductor.codegen.common','new_items')}
def create(n):
    cls=getattr(importlib.import_module(cases[n][0]),n)
    if n=='DocumentModelManager':
        from bokeh.document import Document
        return cls(Document())
    if n in ('OptionsDict','Properties','ScopedDict'):return cls({})
    if n=='CommentValue':return cls({},'# note',False,dict)
    if n=='NodeKeywords':
        from types import SimpleNamespace
        return cls(SimpleNamespace(name='root',parent=None))
    if n=='_MixinDictScrapyItemAdapter':
        from itemadapter.adapter import DictAdapter
        o=DictAdapter({})
        assert type(o).__setitem__ is cls.__setitem__
        return o
    return cls()

