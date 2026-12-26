try: # mDebugOutput use is Optional
  from mDebugOutput import ShowDebugOutput, fShowDebugOutput;
except ModuleNotFoundError as oException:
  if oException.args[0] != "No module named 'mDebugOutput'":
    raise;
  ShowDebugOutput = lambda fx: fx; # NOP
  fShowDebugOutput = lambda x, s0 = None: x; # NOP

try: # m0SSL support is optional
  import mSSL as m0SSL;
except ModuleNotFoundError as oException:
  if oException.args[0] != "No module named 'mSSL'":
    raise;
  m0SSL = None;

from mHTTPConnection import (
  cConnectionAcceptor,
);
from mHTTPProtocol import (
  cInvalidMessageException,
  cResponse,
  cURL,
);
from mMultiThreading import (
  cLock,
  cThread,
  cWithCallbacks,
);
from mNotProvided import (
  fAssertType, 
  fxGetFirstProvidedValue, 
  zNotProvided,
);
from mTCPIPConnection import (
  cTCPIPConnectionDisconnectedException,
  cTCPIPConnectionShutdownException,
  cTCPIPDataTimeoutException,
);

# To turn access to data store in multiple variables into a single transaction, we will create locks.
# These locks should only ever be locked for a short time; if it is locked for too long, it is considered a "deadlock"
# bug, where "too long" is defined by the following value:
gnDeadlockTimeoutInSeconds = 1; # We're not doing anything time consuming, so this should suffice.

class cServer(cWithCallbacks):
  bSSLIsSupported = m0SSL is not None;
  n0DefaultTransactionTimeoutInSeconds = 10;
  n0DefaultIdleTimeoutInSeconds = 60;
  sbDefaultHost = cConnectionAcceptor.sbDefaultHost;
  
  @ShowDebugOutput
  def __init__(oSelf,
    ftxRequestHandler,
    *,
    sbzHost = zNotProvided,
    uzPortNumber = zNotProvided,
    o0SSLContext = None,
    n0zTransactionTimeoutInSeconds = zNotProvided,
    n0zIdleTimeoutInSeconds = zNotProvided,
    nSendDelayPerByteInSeconds = 0,
    bRaiseExceptionsInRequestHandler = False,
  ):
    fAssertType("sbzHost", sbzHost, bytes, zNotProvided);
    fAssertType("uzPortNumber", uzPortNumber, int, zNotProvided);
    if m0SSL:
      fAssertType("o0SSLContext", o0SSLContext, m0SSL.cSSLContext, None);
    else:
      assert o0SSLContext is None, \
          "Cannot load module mSSL; o0SSLContext cannot be %s!" % repr(o0SSLContext);
    fAssertType("n0zTransactionTimeoutInSeconds", n0zTransactionTimeoutInSeconds, int, float, None, zNotProvided);
    fAssertType("n0zIdleTimeoutInSeconds", n0zIdleTimeoutInSeconds, int, float, None, zNotProvided);
    
    oSelf.__ftxRequestHandler = ftxRequestHandler;
    oSelf.__n0TransactionTimeoutInSeconds = fxGetFirstProvidedValue(n0zTransactionTimeoutInSeconds, oSelf.n0DefaultTransactionTimeoutInSeconds);
    oSelf.__n0IdleTimeoutInSeconds = fxGetFirstProvidedValue(n0zIdleTimeoutInSeconds, oSelf.n0DefaultIdleTimeoutInSeconds);
    
    oSelf.__oPropertyAccessTransactionLock = cLock(
      "%s.__oPropertyAccessTransactionLock" % oSelf.__class__.__name__,
      n0DeadlockTimeoutInSeconds = gnDeadlockTimeoutInSeconds
    );
    
    oSelf.__aoConnections = [];
    oSelf.__aoConnectionThreads = [];
    
    oSelf.__bStopping = False;
    oSelf.__oTerminatedLock = cLock(
      "%s.__oTerminatedLock" % oSelf.__class__.__name__,
      bLocked = True
    );
    oSelf.nSendDelayPerByteInSeconds = nSendDelayPerByteInSeconds;
    oSelf.bRaiseExceptionsInRequestHandler = bRaiseExceptionsInRequestHandler;
    
    oSelf.fAddEvents(
      "received connection from client",
      "terminated connection from client",
      
      "securing connection from client",
      "securing connection from client failed",
      "secured connection from client",
      
      "idle timeout for connection from client",
      
      "read bytes", "wrote bytes",
      
      "receiving request from client",
      "receiving request from client failed",
      "received request from client",
      
      "exception in request handler",
      
      "sending response to client",
      "sending response to client failed",
      "sent response to client",
      
      "terminated"
    );
    
    oSelf.__oConnectionAcceptor = cConnectionAcceptor(
      fNewConnectionHandler = oSelf.__fHandleNewConnection,
      sbzHost = sbzHost,
      uzPortNumber = uzPortNumber,
      o0SSLContext = o0SSLContext,
      n0zSecureTimeoutInSeconds = oSelf.__n0TransactionTimeoutInSeconds,
    );
    oSelf.__oConnectionAcceptor.fAddCallbacks({
      "received connection from client": lambda oConnectionAcceptor, oConnection: oSelf.fFireCallbacks(
        "received connection from client",
        oConnection = oConnection,
      ),
      "securing connection from client": lambda oConnectionAcceptor, oConnection, oSSLContext: oSelf.fFireCallbacks(
        "securing connection from client",
        oConnection = oConnection,
        oSSLContext = oSSLContext, 
      ),
      "securing connection from client failed": lambda oConnectionAcceptor, oConnection, oSSLContext, oException: oSelf.fFireCallbacks(
        "securing connection from client failed",
        oConnection = oConnection,
        oSSLContext = oSSLContext,
        oException = oException,
      ),
      "secured connection from client": lambda oConnectionAcceptor, oConnection, oSSLContext: oSelf.fFireCallbacks(
        "secured connection from client",
        oConnection = oConnection,
        oSSLContext = oSSLContext, 
      ),
      "terminated": oSelf.__HandleTerminatedCallbackFromConnectionAcceptor
    });
  
  @property
  def sbHost(oSelf):
    return oSelf.__oConnectionAcceptor.sbHost;
  @property
  def uPortNumber(oSelf):
    return oSelf.__oConnectionAcceptor.uPortNumber;
  @property
  def o0SSLContext(oSelf):
    return oSelf.__oConnectionAcceptor.o0SSLContext;
  @property
  def bSecure(oSelf):
    return oSelf.__oConnectionAcceptor.bSecure;
  @property
  def asbIPAddresses(oSelf):
    return oSelf.__oConnectionAcceptor.asbIPAddresses;
  @property
  def bTerminated(oSelf):
    return not oSelf.__oTerminatedLock.bLocked;
  @property
  def oURL(oSelf):
    return oSelf.foGetURL();

  def fSetSendDelayPerByteInSeconds(oSelf, nSendDelayPerByteInSeconds):
    # Apply to all new connections from now on:
    oSelf.nSendDelayPerByteInSeconds = nSendDelayPerByteInSeconds;
    # Apply to all existing connections:
    for oConnection in oSelf.__aoConnections:
      oConnection.nSendDelayPerByteInSeconds = nSendDelayPerByteInSeconds;
  
  def foGetURL(oSelf, sb0Path = None, sb0Query = None, sb0Fragment = None):
    return cURL(
      sbProtocol = b"https" if oSelf.__oConnectionAcceptor.bSecure else b"http",
      sbHost = oSelf.sbHost,
      u0PortNumber = oSelf.uPortNumber,
      sb0Path = sb0Path,
      sb0Query = sb0Query,
      sb0Fragment = sb0Fragment
    );
  
  def foGetURLForRequest(oSelf, oRequest):
    return oSelf.oURL.foFromRelativeBytesString(oRequest.sbURL);
  
  @ShowDebugOutput
  def __fCheckForTermination(oSelf, bMustBeTerminated = False):
    oSelf.__oPropertyAccessTransactionLock.fAcquire();
    try:
      if oSelf.bTerminated:
        return fShowDebugOutput("Already terminated");
      if not oSelf.__bStopping:
        return fShowDebugOutput("Not stopping");
      if not oSelf.__oConnectionAcceptor.bTerminated:
        return fShowDebugOutput("We may still be accepting connections.");
      if len(oSelf.__aoConnections) > 0:
        fShowDebugOutput("There %s %d open connection%s:" % (
          "is" if len(oSelf.__aoConnections) == 1 else "are",
          len(oSelf.__aoConnections),
          "" if len(oSelf.__aoConnections) == 1 else "s",
        ));
        for oConnection in oSelf.__aoConnections:
          fShowDebugOutput("  %s" % oConnection);
        return;
      if len(oSelf.__aoConnectionThreads) > 0:
        fShowDebugOutput("There are %d running connection threads:" % len(oSelf.__aoConnections));
        for oConnectionThread in oSelf.__aoConnectionThreads:
          fShowDebugOutput("  %s" % oConnectionThread);
        return;
      oSelf.__oTerminatedLock.fRelease();
    finally:
      oSelf.__oPropertyAccessTransactionLock.fRelease();
    fShowDebugOutput("%s terminating." % oSelf.__class__.__name__);
    oSelf.fFireCallbacks("terminated");
  
  def __HandleTerminatedCallbackFromConnectionAcceptor(oSelf, oConnectionAcceptor):
    oSelf.__fCheckForTermination();
  
  @ShowDebugOutput
  def fStop(oSelf):
    if oSelf.bTerminated:
      return fShowDebugOutput("Already terminated");
    if oSelf.__bStopping:
      return fShowDebugOutput("Already stopping");
    fShowDebugOutput("Stopping...");
    # Prevent any new requests from being processed.
    oSelf.__bStopping = True;
    # Prevent any new connections from being accepted.
    oSelf.__oConnectionAcceptor.fStop();
    # Get a list of existing connections that also need to be stopped.
    oSelf.__oPropertyAccessTransactionLock.fAcquire();
    try:
      aoConnections = oSelf.__aoConnections[:];
    finally:
      oSelf.__oPropertyAccessTransactionLock.fRelease();
    if aoConnections:
      fShowDebugOutput("Stopping %d open connections..." % len(aoConnections));
      for oConnection in aoConnections:
        oConnection.fStop();
  
  @ShowDebugOutput
  def fTerminate(oSelf):
    if oSelf.bTerminated:
      return fShowDebugOutput("Already terminated");
    fShowDebugOutput("Terminating...");
    # Prevent any new connections from being accepted.
    oSelf.__oConnectionAcceptor.fTerminate();
    # Prevent any new connections from being accepted.
    oSelf.__bStopping = True;
    # Get a list of existing connections that also need to be terminated.
    oSelf.__oPropertyAccessTransactionLock.fAcquire();
    try:
      aoConnections = oSelf.__aoConnections[:];
    finally:
      oSelf.__oPropertyAccessTransactionLock.fRelease();
    if aoConnections:
      fShowDebugOutput("Terminating %d open connections..." % len(aoConnections));
      for oConnection in aoConnections:
        oConnection.fTerminate();
  
  @ShowDebugOutput
  def fWait(oSelf):
    return oSelf.__oTerminatedLock.fWait();
  @ShowDebugOutput
  def fbWait(oSelf, nTimeoutInSeconds):
    return oSelf.__oTerminatedLock.fbWait(nTimeoutInSeconds);
  
  @ShowDebugOutput
  def __fHandleNewConnection(oSelf, oConnectionAcceptor, oConnection):
    # Apply send delay if any.
    fShowDebugOutput("New connection %s..." % (oConnection,));
    oConnection.nSendDelayPerByteInSeconds = oSelf.nSendDelayPerByteInSeconds;
    oConnection.fAddCallbacks({
      "read bytes": lambda oConnection, sbBytes: oSelf.fFireCallbacks(
        "read bytes",
        oConnection = oConnection,
        sbBytes = sbBytes,
      ),
      "wrote bytes": lambda oConnection, sbBytes: oSelf.fFireCallbacks(
        "wrote bytes",
        oConnection = oConnection,
        sbBytes = sbBytes,
      ),
      "receiving request from client": lambda oConnection: oSelf.fFireCallbacks(
        "receiving request from client",
        oConnection = oConnection,
      ),
      "receiving request from client failed": lambda oConnection, oException: oSelf.fFireCallbacks(
        "receiving request from client failed",
        oConnection = oConnection,
        oException = oException,
      ),
      "received request from client": lambda oConnection, oRequest: oSelf.fFireCallbacks(
        "received request from client",
        oConnection = oConnection,
        oRequest = oRequest,
      ),
      "sending response to client":lambda oConnection, o0Request, oResponse: oSelf.fFireCallbacks(
        "sending response to client",
        oConnection = oConnection,
        o0Request = o0Request,
        oResponse = oResponse,
      ),
      "sending response to client failed":lambda oConnection, o0Request, oResponse, oException: oSelf.fFireCallbacks(
        "sending response to client failed",
        oConnection = oConnection,
        o0Request = o0Request,
        oResponse = oResponse,
        oException = oException,
      ),
      "sent response to client":lambda oConnection, o0Request, oResponse: oSelf.fFireCallbacks(
        "sent response to client",
        oConnection = oConnection,
        o0Request = o0Request,
        oResponse = oResponse,
      ),
    });
    oSelf.__oPropertyAccessTransactionLock.fAcquire();
    try:
      assert not oSelf.bTerminated, \
        "Received a new connection after we've terminated!?";
      if oSelf.__bStopping:
        fShowDebugOutput("Stopping connection since we are stopping...");
        bHandleConnection = False;
      else:
        oThread = cThread(oSelf.__fConnectionThread, oConnection);
        oSelf.__aoConnections.append(oConnection);
        oSelf.__aoConnectionThreads.append(oThread);
        bHandleConnection = True;
    finally:
      oSelf.__oPropertyAccessTransactionLock.fRelease();
    if bHandleConnection:
      oConnection.fAddCallback("terminated", oSelf.__fHandleTerminatedCallbackFromConnection);
      oThread.fStart();
    else:
      oConnection.fStop();
  
  def __fHandleTerminatedCallbackFromConnection(oSelf, oConnection):
    assert oConnection in oSelf.__aoConnections, \
        "What!?";
    oSelf.__oPropertyAccessTransactionLock.fAcquire();
    try:
      oSelf.__aoConnections.remove(oConnection);
    finally:
      oSelf.__oPropertyAccessTransactionLock.fRelease();
    oSelf.fFireCallbacks(
      "terminated connection from client",
      oConnection = oConnection,
    );
    oSelf.__fCheckForTermination();
  
  @ShowDebugOutput
  def __fConnectionThread(oSelf, oConnection):
    oThread = cThread.foGetCurrent();
    try:
      f0NextConnectionHandler = None;
      while not oSelf.__bStopping:
        # Wait for a request if needed and start a transaction, handle errors.
        try:
          fShowDebugOutput("Waiting for request from %s..." % oConnection);
          bTransactionStarted = oConnection.fbWaitUntilBytesAreAvailableForReadingAndStartTransaction(
            n0WaitTimeoutInSeconds = oSelf.__n0IdleTimeoutInSeconds,
            n0TransactionTimeoutInSeconds = oSelf.__n0TransactionTimeoutInSeconds,
          );
        except cTCPIPConnectionShutdownException:
          fShowDebugOutput("Connection %s was shut down." % oConnection);
          break;
        except cTCPIPConnectionDisconnectedException:
          fShowDebugOutput("Connection %s was disconnected." % oConnection);
          break;
        if not bTransactionStarted:
          fShowDebugOutput("Wait for request from %s timed out." % (oConnection,));
          oSelf.fFireCallbacks(
            "idle timeout for connection from client",
            oConnection = oConnection,
            nTimeoutInSeconds = oSelf.__n0IdleTimeoutInSeconds,
          );
          break;
        # At this point we have started a transaction that we MUST end.
        try:
          # Read request, handle errors.
          fShowDebugOutput("Reading request from %s..." % oConnection);
          try:
            # oConnection will fire events that we propagate, which is why
            # we do not fire them here.
            oRequest = oConnection.foReceiveRequest();
          except (
            cTCPIPConnectionShutdownException,
            cTCPIPConnectionDisconnectedException,
            cInvalidMessageException,
            cTCPIPDataTimeoutException,
          ) as oException:
            fShowDebugOutput("Error while receiving request from %s: %s." % (oConnection, oException));
            break;
          # Have the request handler generate a response to the request object
          try:
            (
              o0Response,
              f0NextConnectionHandler
            ) = oSelf.__ftxRequestHandler(oSelf, oConnection, oRequest);
          except Exception as oException:
            fShowDebugOutput("Error while handling request using %s: %s." % (repr(oSelf.__ftxRequestHandler), repr(oException)));
            oSelf.fFireCallbacks(
              "exception in request handler",
              oException = oException,
            );
            o0Response = oRequest.foCreateResponse(
              uzStatusCode = 500,
              sb0Body = b"Internal Server Error",
              bSetContentLengthHeader = True,
            );
            o0ExceptionToRaise = oException if oSelf.bRaiseExceptionsInRequestHandler else None;
          else:
            o0ExceptionToRaise = None;
          if not o0Response:
            fShowDebugOutput("Not sending a response and stopping handling of requests, as instructed by the request handler.");
            break;
          oResponse = o0Response;
          assert isinstance(oResponse, cResponse), \
              "The request handler function returned an invalid o0Response: %s" % repr(o0Response);
          assert f0NextConnectionHandler is None or callable(f0NextConnectionHandler), \
              "The request handler function returned an invalid f0NextConnectionHandler: %s" % repr(o0Response);
          if oSelf.__bStopping:
            oResponse.oHeaders.foReplaceOrAddUniqueNameAndValue(b"Connection", b"Close");
          # Send response, handle errors
          fShowDebugOutput("Sending response %s to %s..." % (oResponse, oConnection));
          bEndLoop = f0NextConnectionHandler is not None;
          try:
            oConnection.fSendResponse(oResponse);
          except (
            cTCPIPConnectionShutdownException,
            cTCPIPConnectionDisconnectedException,
            cTCPIPDataTimeoutException,
          ) as oException:
            fShowDebugOutput("Error while sending response to %s: %s." % (oConnection, oException));
            bEndLoop = True;
          else:
            fShowDebugOutput("Sent response %s to %s..." % (oResponse, oConnection));
            if oRequest.sbVersion != b"HTTP/1.1":
              fShowDebugOutput("Closing connection per request version %s..." % repr(oRequest.sbVersion)[1:]);
              oConnection.fDisconnect();
              bEndLoop = True;
            elif oResponse.sbVersion != b"HTTP/1.1":
              fShowDebugOutput("Closing connection per response version %s..." % repr(oResponse.sbVersion)[1:]);
              oConnection.fDisconnect();
              bEndLoop = True;
            elif oRequest.fbHasConnectionCloseHeader():
              fShowDebugOutput("Closing connection per request header...");
              oConnection.fDisconnect();
              bEndLoop = True;
            elif oResponse.fbHasConnectionCloseHeader():
              fShowDebugOutput("Closing connection per response header...");
              oConnection.fDisconnect();
              bEndLoop = True;
          if o0ExceptionToRaise is not None:
            raise o0ExceptionToRaise;
          elif bEndLoop:
            break;
        finally:
          # End the transaction unless there is a next connection handler
          # This means the connection will not become available for reuse
          # if there is a next connection handler. The next connection
          # handler must make sure the transaction is not ended until
          # it is done and the connection is closed (or can be reused).
          if not f0NextConnectionHandler:
            oConnection.fEndTransaction();
      if f0NextConnectionHandler:
        fShowDebugOutput("Executing the next connection handler.");
        f0NextConnectionHandler(oConnection);
    finally:
      oConnection.fTerminate(); 
      oSelf.__oPropertyAccessTransactionLock.fAcquire();
      try:
        oSelf.__aoConnectionThreads.remove(oThread);
      finally:
        oSelf.__oPropertyAccessTransactionLock.fRelease();
      fShowDebugOutput("Connection thread terminated");
      oSelf.__fCheckForTermination();
  
  def fasGetDetails(oSelf):
    # This is done without a property lock, so race-conditions exist and it
    # approximates the real values.
    if oSelf.bTerminated:
      return ["terminated"];
    return [s for s in [
        str(oSelf.oURL),
        "stopping" if oSelf.__bStopping else None,
        "%s connections" % (len(oSelf.__aoConnections) or "no"),
        "%s connection threads" % (len(oSelf.__aoConnectionThreads) or "no"),
    ] if s];
  
  def __repr__(oSelf):
    sModuleName = ".".join(oSelf.__class__.__module__.split(".")[:-1]);
    return "<%s.%s#%X|%s>" % (sModuleName, oSelf.__class__.__name__, id(oSelf), "|".join(oSelf.fasGetDetails()));
  
  def __str__(oSelf):
    return "%s#%X{%s}" % (oSelf.__class__.__name__, id(oSelf), ", ".join(oSelf.fasGetDetails()));
