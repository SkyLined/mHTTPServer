import os, sys, threading;
sModulePath = os.path.dirname(__file__);
sys.path = [sModulePath] + [sPath for sPath in sys.path if sPath.lower() != sModulePath.lower()];

from fTestDependencies import fTestDependencies;
fTestDependencies("--automatically-fix-dependencies" in sys.argv);
sys.argv = [s for s in sys.argv if s != "--automatically-fix-dependencies"];

try: # mDebugOutput use is Optional
  import mDebugOutput as m0DebugOutput;
except ModuleNotFoundError as oException:
  if oException.args[0] != "No module named 'mDebugOutput'":
    raise;
  m0DebugOutput = None;

guExitCodeInternalError = 1; # Use standard value;
try:
  try:
    from mConsole import oConsole;
  except:
    import sys, threading;
    oConsoleLock = threading.Lock();
    class oConsole(object):
      @staticmethod
      def fOutput(*txArguments, **dxArguments):
        sOutput = "";
        for x in txArguments:
          if isinstance(x, str):
            sOutput += x;
        sPadding = dxArguments.get("sPadding");
        if sPadding:
          sOutput.ljust(120, sPadding);
        oConsoleLock.acquire();
        print(sOutput);
        sys.stdout.flush();
        oConsoleLock.release();
      @staticmethod
      def fStatus(*txArguments, **dxArguments):
        pass;
  
  import os, sys;
  
  from mHTTPProtocol import cURL;
  from mHTTPServer import cServer;
  
  try: # mSSL use is optional
    import mSSL as m0SSL;
  except ModuleNotFoundError as oException:
    if oException.args[0] != "No module named 'mSSL'":
      raise;
    m0SSL = None;
  
  from fTestServer import fTestServer;
  from fTestServerWithBadRequestHandler import fTestRequestHandlerExceptions, fTestServerWithBadRequestHandler;
  fTestRequestHandlerExceptions();
  
  HEADER = 0xFF0A;
  DELETE_FILE = 0xFF0C;
  DELETE_FOLDER = 0xFF04;
  OVERWRITE_FILE = 0xFF0E;
  
  def fShowDeleteOrOverwriteFileOrFolder(sFileOrFolderPath, bFile, s0NewContent):
    if not bFile:
      oConsole.fOutput(DELETE_FOLDER, " - ", sFileOrFolderPath);
    elif s0NewContent is None:
      oConsole.fOutput(DELETE_FILE, " - ", sFileOrFolderPath);
    else:
      oConsole.fOutput(OVERWRITE_FILE, " * ", sFileOrFolderPath, " => %d bytes." % len(s0NewContent));
  
  oEventLock = threading.Lock();
  def fLogEvents(oWithCallbacks, sWithCallbacks = None):
    def fAddCallback(sEventName):
      def fOutputEventDetails(oWithCallbacks, *txArguments, **dxArguments):
        oEventLock.acquire();
        try:
          oConsole.fOutput("┬─event: ", sWithCallbacks or str(oWithCallbacks), " => ", repr(sEventName));
          asArguments = [];
          for xValue in txArguments:
            asArguments.append(repr(xValue));
          for (sName, xValue) in dxArguments.items():
            asArguments.append(f"{repr(sName)} = {repr(xValue)}");
          for sArgument in asArguments[:-1]:
            oConsole.fOutput("├─", sArgument);
          for sArgument in asArguments[-1:]:
            oConsole.fOutput("└─", sArgument);
        finally:
          oEventLock.release();
      
      oWithCallbacks.fAddCallback(sEventName, fOutputEventDetails);
    
    for sEventName in oWithCallbacks.fasGetEventNames():
      fAddCallback(sEventName);
  
  bQuick = False;
  bFull = False;
  f0LogEvents = None;
  # Enable/disable output for all classes
  for sArgument in sys.argv[1:]:
    if sArgument == "--quick": 
      bQuick = True;
    elif sArgument == "--full": 
      bFull = True;
    elif sArgument in ["--events", "--log-events"]:
      f0LogEvents = fLogEvents;
    elif sArgument == "--debug":
      assert m0DebugOutput, \
          "m0DebugOutput module is not available";
      # Turn on debugging for various classes, including a few that are not directly exported.
      import mHTTPConnection, mHTTPServer, mTCPIPConnection;
      m0DebugOutput.fEnableDebugOutputForModule(mHTTPServer);
      m0DebugOutput.fEnableDebugOutputForModule(mHTTPConnection);
      m0DebugOutput.fEnableDebugOutputForModule(mTCPIPConnection);
      from mHTTPProtocol import cRequest, cResponse;
      m0DebugOutput.fEnableDebugOutputForClass(cRequest);
      m0DebugOutput.fEnableDebugOutputForClass(cResponse);
      from mHTTPProtocol.iMessage import iMessage;
      m0DebugOutput.fEnableDebugOutputForClass(iMessage);
      if m0SSL is not None:
        m0DebugOutput.fEnableDebugOutputForModule(m0SSL);
      # Outputting debug information is slow, so increase the timeout!
      cServer.n0DefaultTransactionTimeoutInSeconds = 100;
    else:
      raise AssertionError("Unknown argument %s" % sArgument);
  assert not bQuick or not bFull, \
      "Cannot test both quick and full!";
  
  nEndWaitTimeoutInSeconds = 10;
  sbTestHost = b"localhost";
  
  oLocalNonSecureURL = cURL.foFromBytesString(b"http://%s:28876/local-non-secure" % sbTestHost);
  oLocalSecureURL = cURL.foFromBytesString(b"https://%s:28876/local-secure" % sbTestHost);
  oLocalBadRequestHandlerURL = cURL.foFromBytesString(b"http://%s:28876/local-bad-request-handler" % sbTestHost);
  oConsole.fOutput("\u2500\u2500\u2500\u2500 Creating a cCertificateStore instance ".ljust(160, "\u2500"));
  
  if m0SSL is not None:
    import tempfile;
    sCertificateAuthorityFolderPath = os.path.join(tempfile.gettempdir(), "tmp");
  
    oCertificateAuthority = m0SSL.cCertificateAuthority(sCertificateAuthorityFolderPath, "mHTTP Test");
    if os.path.isdir(sCertificateAuthorityFolderPath):
      if bQuick:
        oConsole.fOutput(HEADER, "\u2500\u2500\u2500\u2500 Reset Certificate Authority folder... ", sPadding = "\u2500");
        oCertificateAuthority.fResetCacheFolder(fShowDeleteOrOverwriteFileOrFolder);
      else:
        oConsole.fOutput(HEADER, "\u2500\u2500\u2500\u2500 Delete Certificate Authority folder... ", sPadding = "\u2500");
        oCertificateAuthority.fDeleteCacheFolder(fShowDeleteOrOverwriteFileOrFolder);
    # Create a self-signed certificate for the test host.
    oCertificateAuthority.foGenerateServersideSSLContextForHost(sbTestHost);
    oConsole.fOutput("  oCertificateAuthority = %s" % oCertificateAuthority);
  
  fTestServer(
    None,
    oLocalNonSecureURL,
    nEndWaitTimeoutInSeconds,
    f0LogEvents,
  );
  if m0SSL is not None:
    fTestServer(
      oCertificateAuthority,
      oLocalSecureURL,
      nEndWaitTimeoutInSeconds,
      f0LogEvents,
    );
  fTestServerWithBadRequestHandler(
    oLocalBadRequestHandlerURL,
    nEndWaitTimeoutInSeconds,
    f0LogEvents,
  );

  if m0SSL is not None:
    if not bQuick:
      oConsole.fOutput(HEADER, "\u2500\u2500\u2500\u2500 Delete Certificate Authority folder... ", sPadding = "\u2500");
      oCertificateAuthority.fDeleteCacheFolder(fShowDeleteOrOverwriteFileOrFolder);
  
  oConsole.fOutput("+ Done.");
  
except Exception as oException:
  if m0DebugOutput:
    m0DebugOutput.fTerminateWithException(oException, guExitCodeInternalError, bShowStacksForAllThread = True);
  raise;
