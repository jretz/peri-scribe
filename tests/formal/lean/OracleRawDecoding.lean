import PeriScribe.RawDecoding
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

namespace PeriScribe.RawDecodingOracle

def integer : String → Except String Int := readInteger "Invalid integer"

def candidate (text : String) : Except String (RawDecoding.Candidate Int) := do
  match text.splitOn ":" with
  | ["missing"] => return .missing
  | ["boolean"] => return .boolean true
  | ["malformed"] => return .malformed
  | ["nonfinite"] => return .nonfinite
  | ["value", value] => return .usable (← integer value)
  | _ => throw s!"Invalid candidate: {text}"

def instant (text : String) : Except String (Option Int) := do
  match text.splitOn ":" with
  | ["invalid"] => return none
  | ["wall", wall, offset] =>
    return RawDecoding.normalize (← integer wall) (← integer offset)
  | ["milliseconds", value] => return RawDecoding.milliseconds (← integer value)
  | _ => throw s!"Invalid instant: {text}"

def render : Option Int → String
  | none => "0"
  | some value => s!"1 {value}"

def respond (line : String) : Except String String := do
  match line.splitOn "|" with
  | ["fields", values] =>
    let parsed ← (spaceFields values).mapM candidate
    return render (RawDecoding.first RawDecoding.decode parsed)
  | ["times", values] =>
    let parsed ← (spaceFields values).mapM instant
    return render (RawDecoding.first id parsed)
  | _ => throw "Expected fields|candidates or times|instants"

end PeriScribe.RawDecodingOracle

def main : IO UInt32 :=
  runOracle PeriScribe.RawDecodingOracle.respond
