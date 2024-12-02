import urllib.request;

from mHTTPServer import cHTTPServer;
from mConsole import oConsole;

def ftxBadRequestHandler(
  oHTTPServer,
  oConnection,
  oRequest,
):
  global guRequestsReceived;
  guRequestsReceived += 1;
  oConsole.fOutput("* Throwing an exception from within the request handler...");
  raise Exception();

def fTestServerWithBadRequestHandler(
  oServerURL,
  nEndWaitTimeoutInSeconds,
  f0LogEvents,
):
  global guRequestsReceived;
  guRequestsReceived = 0;
  assert not oServerURL.bSecure, \
      "Cannot test with a secure server (%s)!" % oServerURL;
  o0ServerSideSSLContext = None;
  o0ClientSidePythonSSLContextWithCheckHost = None;
  oConsole.fOutput("──── Creating a cHTTPServer instance at %s... " % oServerURL, sPadding = "─");
  oHTTPServer = cHTTPServer(ftxBadRequestHandler, oServerURL.sbHost, oServerURL.uPortNumber, o0ServerSideSSLContext);
  if f0LogEvents: f0LogEvents(oHTTPServer, "oHTTPServer");
  sServerURL = str(oServerURL.sbAbsolute, "ascii", "strict");

  def fMakeRequestAndAssertHTTP500():
    try:
      oResponse = urllib.request.urlopen(sServerURL, context = o0ClientSidePythonSSLContextWithCheckHost);
    except urllib.request.HTTPError as oHTTPError:
      assert oHTTPError.status == 500, \
          "Expected a HTTP 500 error, got %s" % repr(oHTTPError);
    else:
      raise AssertionError("Expected a HTTP 500 error, got response %s" % repr(oResponse));
  oConsole.fOutput("──── Making a first test request to %s... " % oServerURL, sPadding = "─");
  fMakeRequestAndAssertHTTP500();
  assert guRequestsReceived == 1, \
      "The server was expected to have received 1 request, but got %d instead" % guRequestsReceived;
  oConsole.fOutput("──── Making a second test request to %s... " % oServerURL, sPadding = "─");
  fMakeRequestAndAssertHTTP500();
  oConsole.fOutput("──── Stopping the cHTTPServer instance at %s... " % oServerURL, sPadding = "─");
  oHTTPServer.fStop();
  assert oHTTPServer.fbWait(nEndWaitTimeoutInSeconds), \
      "cHTTPServer instance did not stop in time";
