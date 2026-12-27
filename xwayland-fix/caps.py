#!/usr/bin/python3
# caps.py: asks the X server in $DISPLAY whether it offers explicit sync to programs (Present capability 16). Only reads.
import ctypes as C
x=C.CDLL('libxcb.so.1'); p=C.CDLL('libxcb-present.so.0'); V=C.c_void_p; U=C.c_uint32
x.xcb_connect.restype=V; x.xcb_connection_has_error.argtypes=[V]; x.xcb_generate_id.argtypes=[V]; x.xcb_get_setup.argtypes=[V]; x.xcb_get_setup.restype=V
class It(C.Structure): _fields_=[('d',C.POINTER(U)),('r',C.c_int),('i',C.c_int)]
x.xcb_setup_roots_iterator.argtypes=[V]; x.xcb_setup_roots_iterator.restype=It
class K(C.Structure): _fields_=[('s',C.c_uint)]
p.xcb_present_query_version.argtypes=[V,U,U]; p.xcb_present_query_version.restype=K; p.xcb_present_query_version_reply.argtypes=[V,K,V]; p.xcb_present_query_version_reply.restype=V
p.xcb_present_query_capabilities.argtypes=[V,U]; p.xcb_present_query_capabilities.restype=K; p.xcb_present_query_capabilities_reply.argtypes=[V,K,V]; p.xcb_present_query_capabilities_reply.restype=V
c=x.xcb_connect(None,None); assert not x.xcb_connection_has_error(c),'no X server'
p.xcb_present_query_version_reply(c,p.xcb_present_query_version(c,1,4),None)
r=p.xcb_present_query_capabilities_reply(c,p.xcb_present_query_capabilities(c,x.xcb_setup_roots_iterator(x.xcb_get_setup(c)).d[0]),None)
v=C.cast(r+8,C.POINTER(U))[0]; print('capabilities',v,'-> explicit sync', 'OFFERED' if v&16 else 'not offered')
