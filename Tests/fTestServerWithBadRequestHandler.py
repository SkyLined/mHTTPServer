import urllib.request;

from mHTTPServer import cServer;
from mConsole import oConsole;

def ftxBadRequestHandler(
  oHTTPServer,
  oConnection,
  oRequest,
):
  global guRequestsReceived;
  guRequestsReceived += 1;
  if guRequestsReceived == 1:
    oConsole.fOutput("* Throwing an exception from within the request handler...");
    raise Exception();
  elif guRequestsReceived == 2:
    oConsole.fOutput("* Throwing an exception by returning wrong type...");
    return 1;
  elif guRequestsReceived == 3:
    oConsole.fOutput("* Throwing an exception by returning wrong number of elements in tuple...");
    return (1, 2, 3);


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
  oConsole.fOutput("──── Creating a cServer instance at %s... " % oServerURL, sPadding = "─");
  oHTTPServer = cServer(
    ftxBadRequestHandler,
    sbzHost = oServerURL.sbHost,
    uzPortNumber = oServerURL.uPortNumber,
    o0SSLContext = o0ServerSideSSLContext,
    # We're testing if the server handles these, so don't ask it to throw them.
    bRaiseExceptionsInRequestHandler = False,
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
  oConsole.fOutput("──── Making a third test request to %s... " % oServerURL, sPadding = "─");
  fMakeRequestAndAssertHTTP500();
  oConsole.fOutput("──── Stopping the cServer instance at %s... " % oServerURL, sPadding = "─");
  oHTTPServer.fStop();
  assert oHTTPServer.fbWait(nEndWaitTimeoutInSeconds), \
      "cServer instance did not stop in time";
