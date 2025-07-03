import urllib.request;

from mHTTPServer import cServer;
from mConsole import oConsole;

def ftxRequestHandler(
  oHTTPServer,
  oConnection,
  oRequest,
):
  global guRequestsReceived;
  guRequestsReceived += 1;
  oConsole.fOutput("Client->Server oRequest: ", str(oRequest));
  oResponse = oRequest.foCreateResponse(
    sb0Body = b"Hello, world!",
    bSetContentLengthHeader = True,
  );
  oConsole.fOutput("Client<-Server oResponse: ", str(oResponse));
  return (
    oResponse,
    None, # No next connection handler
  );


def fTestServer(
  o0CertificateAuthority,
  oServerURL,
  nEndWaitTimeoutInSeconds,
  f0LogEvents,
):
  global guRequestsReceived;
  guRequestsReceived = 0;
  if oServerURL.bSecure:
    assert o0CertificateAuthority, \
        "Cannot test a secure server (%s) without a certificate authority!" % oServerURL;
    oConsole.fOutput("──── Creating a cSSLContext instance for %s... " % repr(oServerURL.sbHost), sPadding = "─");
    o0ServerSideSSLContext = o0CertificateAuthority.fo0GetServersideSSLContextForHost(oServerURL.sbHost);
    assert o0ServerSideSSLContext, \
        "No Certificate for host %s has been created using the Certificate Authority!" % repr(oServerURL.sbHost);
    oConsole.fOutput("* o0ServerSideSSLContext for ", str(oServerURL.sbHost, 'latin1'), ": ", str(o0ServerSideSSLContext));
    o0ClientSideSSLContext = o0CertificateAuthority.fo0GetClientSSLContextForHost(oServerURL.sbHost);
    assert o0ServerSideSSLContext, \
        "No Certificate for host %s has been created using the Certificate Authority!" % repr(oServerURL.sbHost);
    oConsole.fOutput("* o0ClientSideSSLContext for ", str(oServerURL.sbHost, 'latin1'), ": ", str(o0ClientSideSSLContext));
    o0ClientSidePythonSSLContextWithCheckHost = o0ClientSideSSLContext._cSSLContext__o0PythonSSLContextWithCheckHost;
  else:
    o0ServerSideSSLContext = None;
    o0ClientSidePythonSSLContextWithCheckHost = None;
  
  oConsole.fOutput("──── Creating a cServer instance at %s... " % oServerURL, sPadding = "─");
  oHTTPServer = cServer(
    ftxRequestHandler,
    sbzHost = oServerURL.sbHost,
    uzPortNumber = oServerURL.uPortNumber,
    o0SSLContext = o0ServerSideSSLContext,
    bRaiseExceptionsInRequestHandler = True,
  );
  if f0LogEvents: f0LogEvents(oHTTPServer, "oHTTPServer");
  for sEventName in oHTTPServer.fasGetEventNames():
    (lambda sEventName: oHTTPServer.fAddCallback(
      sEventName,
      lambda oEventSource, **dxArguments: oConsole.fOutput(
        "*** %s %s: %s" % (
          oEventSource,
          sEventName,
          ", ".join(
            "%s=%s" % (sArgumentName, str(xArgumentValue))
            for (sArgumentName, xArgumentValue) in dxArguments.items()
          )
        )
      ),
    ))(sEventName);
  sServerURL = str(oServerURL.sbAbsolute, "ascii", "strict");
  
  oConsole.fOutput("──── Making a first test request to %s... " % oServerURL, sPadding = "─");
  oResponse = urllib.request.urlopen(sServerURL, context = o0ClientSidePythonSSLContextWithCheckHost);
  assert guRequestsReceived == 1, \
      "The server was expected to have received 1 request, but got %d instead" % guRequestsReceived;
  
  oConsole.fOutput("──── Making a second test request to %s... " % oServerURL, sPadding = "─");
  oResponse = urllib.request.urlopen(sServerURL, context = o0ClientSidePythonSSLContextWithCheckHost);
  assert guRequestsReceived == 2, \
      "The server was expected to have received 2 requests, but got %d instead" % guRequestsReceived;
  
  oConsole.fOutput("──── Stopping the cServer instance at %s... " % oServerURL, sPadding = "─");
  oHTTPServer.fStop();
  assert oHTTPServer.fbWait(nEndWaitTimeoutInSeconds), \
      "cServer instance did not stop in time";
