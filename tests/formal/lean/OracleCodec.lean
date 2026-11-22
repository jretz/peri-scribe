import PeriScribe.CacheCodec
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

open PeriScribe.CacheCodec

def numbers (text : String) : Except String (List Nat) :=
  (spaceFields text).mapM (readNatural "Expected natural number")

def token (text : String) : Except String Token := do
  match ← numbers text with
  | 0 :: tag :: payload => return .scalar tag payload
  | [1, tag] => return .empty tag
  | [2, tag] => return .branch tag
  | _ => throw "Expected scalar, empty, or branch token"

def tokens (text : String) : Except String (List Token) :=
  if text.isEmpty then pure [] else (text.splitOn ";").mapM token

def respond (line : String) : Except String String := do
  match line.splitOn "|" with
  | ["json-equal", left, right] =>
    let some first := read (← tokens left) | throw "Expected complete first JSON tree"
    let some second := read (← tokens right) | throw "Expected complete second JSON tree"
    let identity := fun a b => decide (a = b)
    return if compareScalarIdentity identity first second then "1" else "0"
  | [left, right] =>
    let first ← tokens left
    let second ← tokens right
    let one := read first
    let two := read second
    let result := [one.isSome, two.isSome, decide (one = two), decide (first = second)]
    return String.intercalate " " (result.map fun item => if item then "1" else "0")
  | _ => throw "Expected two token sequences"

def main : IO UInt32 :=
  runOracle respond
