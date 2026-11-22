import PeriScribe.IncidentHistory
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

namespace PeriScribe.IncidentOracle

/-- Invalid input must fail explicitly rather than reduce the checked case domain. -/
def natural : String → Except String Nat := readNatural "Expected natural number"

def optional : String → Except String (Option Nat) := readOptional "-1" natural

def boolean (value : String) : Except String Bool :=
  if value = "0" then pure false else if value = "1" then pure true
  else throw "Expected Boolean"

def entry (text : String) : Except String IncidentHistory.Entry := do
  match text.splitOn "," with
  | [time, direct, serial, file, report, confirmed, field, value] =>
    return ⟨← natural time, ← boolean direct, ← natural serial, ← natural file,
      ← optional report, ← boolean confirmed, ← natural field, ← natural value⟩
  | _ => throw "Expected incident field vector"

def encode (item : IncidentHistory.Entry) : List Int :=
  [item.time, if item.direct then 1 else 0, item.serial, item.file,
    (item.report.map Int.ofNat).getD (-1), if item.confirmed then 1 else 0,
    item.field, item.value]

def respond (words : List String) : Except String String := do
  match words with
  | "history" :: entries =>
    let results := IncidentHistory.reconcile (← entries.mapM entry)
    return String.intercalate " " ((results.flatMap encode).map toString)
  | _ => throw "Expected history followed by incident fields"

end PeriScribe.IncidentOracle

def main : IO UInt32 :=
  runOracle fun line => PeriScribe.IncidentOracle.respond (spaceFields line)
