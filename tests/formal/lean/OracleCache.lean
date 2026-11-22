import PeriScribe.CacheDependencies
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

def numbers (text : String) : Except String (List Nat) :=
  (spaceFields text).mapM (readNatural "Expected natural number")

def respond (line : String) : Except String String := do
  match line.splitOn "|" with
  | [required, keyed, first, second] =>
    let result := PeriScribe.CacheDependencies.check (← numbers required)
      (← numbers keyed) (← numbers first) (← numbers second)
    return renderFields result
  | _ => throw "Expected required fields, key fields, and two input vectors"

def main : IO UInt32 :=
  runOracle respond
