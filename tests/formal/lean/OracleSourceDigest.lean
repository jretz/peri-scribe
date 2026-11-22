import PeriScribe.SourceDigest
import PeriScribe.SourceManifest
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

open PeriScribe.SourceDigest

def numbers (text : String) : Except String (List Nat) :=
  (spaceFields text).mapM (readNatural "Expected natural number")

def inventoryPairs : List (List Nat) → Except String (List (List Nat × List Nat))
  | [] => return []
  | path :: content :: rest => return (path, content) :: (← inventoryPairs rest)
  | [_] => throw "Expected paired path and content fields"

def respond (line : String) : Except String (List Nat) := do
  match line.splitOn "|" with
  | "inventory" :: parts =>
    return PeriScribe.SourceManifest.inventoryFields
      (← inventoryPairs (← parts.mapM numbers))
  | "fields" :: parts => return fields (← parts.mapM numbers)
  | ["rows", values] => return orderedRows (← numbers values)
  | ["content", schema, rows] =>
    let (header, ordered) := content (← numbers schema) (← numbers rows)
    return header.length :: (header ++ ordered)
  | _ => throw "Expected inventory, fields, rows, or content request"

def main : IO UInt32 :=
  runOracle fun line => renderFields <$> respond line
