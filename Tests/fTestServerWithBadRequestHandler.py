import http.client, threading, urllib.request;
from unittest.mock import MagicMock, patch;

from mHTTPProtocol import cRequest;
from mHTTPServer import cServer;
from mConsole import oConsole;
from mMultiThreading import cThread;
from mTCPIPConnection import cTCPIPConnectionDisconnectedException;

def fTestRequestHandlerExceptions():
  for (bRaiseExceptions, bFailSending) in ((False, False), (True, False), (True, True)):
    oError = ValueError("request handler failed");
    aoCallbackExceptions = [];
    def ftxRaise(oServer, oConnection, oRequest):
      raise oError;
    oServer = cServer(
      ftxRaise,
      sbzHost = b"127.0.0.1",
      uzPortNumber = 0,
      bRaiseExceptionsInRequestHandler = bRaiseExceptions,
    );
    try:
      oServer.fAddCallback(
        "exception in request handler",
        lambda oSender, *, oException: aoCallbackExceptions.append(oException),
      );
      oConnection = MagicMock();
      oConnection.fbWaitUntilBytesAreAvailableForReadingAndStartTransaction.return_value = True;
      oConnection.foReceiveRequest.return_value = cRequest(sbURL = b"/", sbzVersion = b"HTTP/1.0");
      if bFailSending:
        oConnection.fSendResponse.side_effect = cTCPIPConnectionDisconnectedException("disconnected while sending");
      oThread = object();
      oServer._cServer__aoConnectionThreads.append(oThread);
      with patch.object(cThread, "foGetCurrent", return_value = oThread):
        try:
          oServer._cServer__fConnectionThread(oConnection);
        except Exception as oException:
          assert bRaiseExceptions, oException;
          assert oException is oError, repr(oException);
          oTraceback = oException.__traceback__;
          asFunctionNames = [];
          while oTraceback:
            asFunctionNames.append(oTraceback.tb_frame.f_code.co_name);
            oTraceback = oTraceback.tb_next;
          assert "ftxRaise" in asFunctionNames, asFunctionNames;
        else:
          assert not bRaiseExceptions, "Expected the request handler exception";
      assert aoCallbackExceptions == [oError], aoCallbackExceptions;
      oConnection.fSendResponse.assert_called_once();
      oResponse = oConnection.fSendResponse.call_args.args[0];
      assert oResponse.uStatusCode == 500, oResponse;
      assert oResponse.sbBody == b"Internal Server Error", oResponse.sbBody;
      oConnection.fEndTransaction.assert_called_once();
      oConnection.fTerminate.assert_called_once();
    finally:
      oServer.fStop();
      assert oServer.fbWait(5), "cServer did not stop";

  for bRaiseExceptions in (False, True):
    oError = ValueError("request handler failed");
    aoCallbackExceptions = [];
    aoThreadExceptions = [];
    oThreadFinished = threading.Event();
    def ftxRaise(oServer, oConnection, oRequest):
      raise oError;
    oServer = cServer(
      ftxRaise,
      sbzHost = b"127.0.0.1",
      uzPortNumber = 0,
      bRaiseExceptionsInRequestHandler = bRaiseExceptions,
    );
    try:
      oServer.fAddCallback(
        "exception in request handler",
        lambda oSender, *, oException: aoCallbackExceptions.append(oException),
      );
      fConnectionThread = oServer._cServer__fConnectionThread;
      def fCaptureConnectionThread(oConnection):
        try:
          fConnectionThread(oConnection);
        except Exception as oException:
          aoThreadExceptions.append(oException);
        finally:
          oThreadFinished.set();
      with patch.object(oServer, "_cServer__fConnectionThread", fCaptureConnectionThread):
        oClient = http.client.HTTPConnection("127.0.0.1", oServer.uPortNumber, timeout = 5);
        try:
          oClient.request("GET", "/", headers = {"Connection": "close"});
          oResponse = oClient.getresponse();
          assert oResponse.status == 500, oResponse.status;
          assert oResponse.read() == b"Internal Server Error";
        finally:
          oClient.close();
        assert oThreadFinished.wait(5), "Connection thread did not finish";
      assert aoCallbackExceptions == [oError], aoCallbackExceptions;
      assert aoThreadExceptions == ([oError] if bRaiseExceptions else []), aoThreadExceptions;
    finally:
      oServer.fStop();
      assert oServer.fbWait(5), "cServer did not stop";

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
