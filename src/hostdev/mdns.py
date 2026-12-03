"""Publish a ``.local`` name on the LAN as an mDNS CNAME of the name of this Mac.

macOS keeps the address of the name of the Mac up to date on each network. The CNAME
record holds no address, thus the alias follows the Mac when the network changes.
The record stays published while the process runs.
"""
import ctypes
import subprocess

DNS_SD_LIBRARY = "/usr/lib/libSystem.B.dylib"
FLAG_UNIQUE = 0x20  # kDNSServiceFlagsUnique: a second owner of the name is a conflict
TYPE_CNAME = 5
CLASS_IN = 1
TTL = 120
CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
                            ctypes.c_int32, ctypes.c_void_p)


def wire(name):
    """The DNS wire format of a name: each label with its length, then a zero byte."""
    return b"".join(bytes([len(part)]) + part.encode() for part in name.split(".")) + b"\0"


def local_host_name():
    """The mDNS name of this Mac, for example ``my-mac.local``."""
    done = subprocess.run(["scutil", "--get", "LocalHostName"], capture_output=True,
                          text=True, check=True)
    return done.stdout.strip() + ".local"


class CnamePublisher:
    """One CNAME record: ``alias`` points to ``target``."""

    def __init__(self, alias, target):
        self._alias = alias
        self._target = target
        self._error = 0
        self._callback = CALLBACK(self.registered)

    @property
    def alias(self):
        return self._alias

    @property
    def target(self):
        return self._target

    @property
    def error(self):
        return self._error

    def registered(self, connection, record, flags, error, context):
        """The answer of mDNSResponder to the registration."""
        self._error = error

    def run(self):
        """Register the record and keep it. Return the dns_sd error code when one occurs."""
        library = ctypes.CDLL(DNS_SD_LIBRARY)
        connection = ctypes.c_void_p()
        error = library.DNSServiceCreateConnection(ctypes.byref(connection))
        if error:
            return error
        record = ctypes.c_void_p()
        data = wire(self.target)
        error = library.DNSServiceRegisterRecord(
            connection, ctypes.byref(record), ctypes.c_uint32(FLAG_UNIQUE), ctypes.c_uint32(0),
            self.alias.encode(), ctypes.c_uint16(TYPE_CNAME), ctypes.c_uint16(CLASS_IN),
            ctypes.c_uint16(len(data)), data, ctypes.c_uint32(TTL), self._callback, None)
        while not error:
            error = library.DNSServiceProcessResult(connection) or self.error
        return error
