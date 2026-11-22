namespace PeriScribe.OracleProtocol

/-- The caller supplies the field description reported for an invalid numeric token. -/
def readNatural (expected token : String) : Except String Nat :=
  match token.toNat? with
  | some value => .ok value
  | none => .error s!"{expected}: {token}"

def readInteger (expected token : String) : Except String Int :=
  match token.toInt? with
  | some value => .ok value
  | none => .error s!"{expected}: {token}"

/-- Each protocol chooses the token that represents an absent field. -/
def readOptional (missing : String) (parse : String → Except String α)
    (token : String) : Except String (Option α) :=
  if token = missing then pure none else some <$> parse token

/-- In variable-length vectors, repeated spaces separate fields without adding entries.
-/
def spaceFields (line : String) : List String :=
  (line.splitOn " ").filter (· != "")

def renderFields [ToString α] (values : List α) : String :=
  String.intercalate " " (values.map toString)

/-- Serve one response per line and stop on the first malformed conformance request. -/
def runOracle (respond : String → Except String String) : IO UInt32 := do
  let input ← IO.getStdin
  let output ← IO.getStdout
  repeat
    let line ← input.getLine
    if line.isEmpty then break
    match respond line.trimAscii.toString with
    | .ok response => output.putStrLn response
    | .error message =>
      (← IO.getStderr).putStrLn message
      return 1
  return 0

end PeriScribe.OracleProtocol
