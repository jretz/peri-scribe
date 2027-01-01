import PeriScribe.FireActivity
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

namespace PeriScribe.ActivityOracle

def integer : String → Except String Int :=
  readInteger "Expected signed elapsed seconds"

def natural : String → Except String Nat :=
  readNatural "Expected exact nonnegative acres"

def observation (text : String) : Except String FireActivity.Observation := do
  match text.splitOn "," with
  | [time, area] => return ⟨← integer time, ← natural area⟩
  | _ => throw "Expected time,area"

def observations (text : String) : Except String (List FireActivity.Observation) :=
  (text.trimAscii.toString.splitOn " " |>.filter (· != "")).mapM observation

def statusCode : FireActivity.Status → Nat
  | .inactive => 0
  | .active => 1
  | .holding => 2

def windowText (value : Option (Nat × Nat)) : String :=
  match value with
  | none => "-1 -1"
  | some (baseline, growth) => s!"{baseline} {growth}"

def respond (line : String) : Except String String := do
  match line.splitOn "|" with
  | [header, reported, mapped] =>
    match header.trimAscii.toString.splitOn " " with
    | ["status", source, reference] =>
      if source != "0" && source != "1" then throw "Expected source activity 0 or 1"
      return toString (statusCode (FireActivity.status (source == "1")
        (← integer reference) (← observations reported) (← observations mapped)))
    | _ => throw "Expected status sourceActive reference"
  | [query] =>
    match query.splitOn " " with
    | ["crosses", before, after, initial, final] =>
      return if FireActivity.crosses (← integer before) (← integer after)
        (← natural initial) (← natural final) then "1" else "0"
    | _ => throw "Expected crosses before after initial final"
  | [header, rows] =>
    match header.trimAscii.toString.splitOn " " with
    | ["window", reference, width] =>
      return windowText (FireActivity.window (← integer reference) (← integer width)
        (← observations rows))
    | _ => throw "Expected window reference width"
  | _ => throw "Unexpected activity request sections"

end PeriScribe.ActivityOracle

def main : IO UInt32 :=
  runOracle PeriScribe.ActivityOracle.respond
