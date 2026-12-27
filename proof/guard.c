#define PY_SSIZE_T_CLEAN
#include <Python.h>
/* Pinned Python objects are owned by immutable tuples, not borrowed across calls. */
static int same(PyObject *fn, PyObject *pin) {
    if (!PyTuple_CheckExact(pin) || PyTuple_GET_SIZE(pin)!=3 || !PyFunction_Check(fn) ||
        fn!=PyTuple_GET_ITEM(pin,0) || PyFunction_GET_CODE(fn)!=PyTuple_GET_ITEM(pin,1)) return 0;
    PyObject *d=PyFunction_GET_DEFAULTS(fn);
    return (d?d:Py_None)==PyTuple_GET_ITEM(pin,2) &&
        PyFunction_GET_KW_DEFAULTS(fn)==NULL && PyFunction_GET_CLOSURE(fn)==NULL;
}
static PyObject *test(PyObject *mod,PyObject *const *v,Py_ssize_t n) {
    if(n!=5 || !PyTuple_CheckExact(v[0]) || PyTuple_GET_SIZE(v[0])!=9 || !PyDict_CheckExact(v[2])) Py_RETURN_FALSE;
    PyObject **a=PySequence_Fast_ITEMS(v[0]);
    if((PyObject *)Py_TYPE(v[1])!=a[0] || v[4]!=a[1] || !same(v[3],a[2])) Py_RETURN_FALSE;
    PyObject *probe=PyDict_GetItemString(PyFunction_GET_GLOBALS(v[3]),"probe");
    if(!probe || !same(probe,a[3])) Py_RETURN_FALSE;
    PyObject *tab=PyDict_GetItem(v[2],a[4]);
    if(!tab || (PyObject *)Py_TYPE(tab)!=a[5]) Py_RETURN_FALSE;
    if(!PyDict_CheckExact(tab)) {
        PyObject *fac=PyObject_GetAttrString(tab,"default_factory");
        if(!fac) {if(!PyErr_ExceptionMatches(PyExc_AttributeError))return NULL; PyErr_Clear();fac=Py_NewRef(Py_None);}
        int eq=fac==a[6];Py_DECREF(fac);if(!eq)Py_RETURN_FALSE;
    } else if(a[6]!=Py_None) Py_RETURN_FALSE;
    if (!PyTuple_CheckExact(a[7])) Py_RETURN_FALSE;
    for(Py_ssize_t i=0;i<PyTuple_GET_SIZE(a[7]);i++) {
        PyObject *edge=PyTuple_GET_ITEM(a[7],i);
        if(!PyTuple_CheckExact(edge) || PyTuple_GET_SIZE(edge)!=3) Py_RETURN_FALSE;
        PyObject *key=PyTuple_GET_ITEM(edge,0);
        if(PyDict_Contains(v[2],key)!=0) Py_RETURN_FALSE;
        PyObject *fn=PyObject_GetAttr(a[0],key);
        if(!fn)return NULL;
        if(PyTuple_GET_ITEM(edge,1)!=Py_None){
            if(fn!=PyTuple_GET_ITEM(edge,1)){Py_DECREF(fn);Py_RETURN_FALSE;}
            PyObject *g=PyObject_GetAttrString(fn,"fget");Py_DECREF(fn);if(!g)return NULL;fn=g;
        }
        int ok=same(fn,PyTuple_GET_ITEM(edge,2));Py_DECREF(fn);
        if(!ok)Py_RETURN_FALSE;
    }
    if(a[8]!=Py_None) {
        PyObject *t=PyObject_GetAttrString(v[1],"getsizeof");if(!t)return NULL;
        int eq=t==a[8];Py_DECREF(t);if(!eq)Py_RETURN_FALSE;
    }
    Py_RETURN_TRUE;
}
static PyMethodDef methods[]={{"test",(PyCFunction)test,METH_FASTCALL,"Check service binding."},{NULL,NULL,0,NULL}};
static struct PyModuleDef module={PyModuleDef_HEAD_INIT,"checkplan",NULL,-1,methods};
PyMODINIT_FUNC PyInit_checkplan(void){return PyModule_Create(&module);}
