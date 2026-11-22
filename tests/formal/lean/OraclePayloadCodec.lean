import PeriScribe.PayloadCodec
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

open PeriScribe.PayloadCodec

def respond (line : String) : Except String String := do
  let numbers ← (spaceFields line).mapM (readNatural "Expected natural number")
  match numbers with
  | width :: values =>
    if width = 0 then throw "Expected positive lane width"
    if values.any (· ≥ 256) then throw "Expected bytes"
    return String.intercalate " "
      ((encodedLanes width (values.map (BitVec.ofNat 8))).map (fun byte => toString byte.toNat))
  | [] => throw "Expected lane width and bytes"

def main : IO UInt32 :=
  runOracle respond
