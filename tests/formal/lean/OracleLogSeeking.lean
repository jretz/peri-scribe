import PeriScribe.LogSeeking
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

open PeriScribe.LogSeeking

def natural : String → Except String Nat := readNatural "Invalid natural number"

def record (text : String) : Except String Record := do
  match text.splitOn ":" with
  | [width, timestamp, inclusion] =>
    let bytes ← natural width
    if bytes = 0 then throw "Complete records must have positive byte lengths"
    let time ← if timestamp = "-" then pure none else some <$> natural timestamp
    if inclusion != "0" && inclusion != "1" then throw "Invalid inclusion flag"
    return ⟨bytes, time, inclusion = "1", 0⟩
  | _ => throw "Expected byte-length:timestamp:inclusion"

def respond (line : String) : Except String String := do
  match line.splitOn "|" with
  | [cutoff, upper, unfinished, body] =>
    let since ← natural cutoff
    let upperBound ← if upper = "-" then pure none else some <$> natural upper
    let tail ← natural unfinished
    let parsed ← if body.isEmpty then pure [] else (body.splitOn ";").mapM record
    let records := parsed.zipIdx.map fun (item, index) => {item with serial := index}
    let start := seek since records tail
    let fileBytes := size records + tail
    let searched := boundedBinarySearch (fun query => timestampProbe since 0 query records)
      (fun query _ => followingBoundary 0 query records) (fileBytes + 1) 0 fileBytes fileBytes
    let plain := safeWindow since upperBound (dropBytes start records)
    let compressed := safeWindow since upperBound records
    let values := [start, searched, plain.length] ++ plain.map Record.serial ++
      [compressed.length] ++ compressed.map Record.serial
    return renderFields values
  | _ => throw "Expected cutoff|upper|unfinished-bytes|records"

def main : IO UInt32 :=
  runOracle respond
