import PeriScribe.OutputText
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

namespace PeriScribe.OutputTextOracle

def numbers (text : String) : Except String (List Nat) :=
  (spaceFields text).mapM (readNatural "Invalid codepoint")

def respond (line : String) : Except String String := do
  match line.splitOn "|" with
  | [operation, input] =>
    let values ← numbers input
    match operation with
    | "normalize" => return renderFields (OutputText.normalize values)
    | "markdown" =>
      return renderFields
        ((OutputText.wire OutputText.markdownReserved values).toList.map Char.toNat)
    | "xml" =>
      return renderFields
        ((OutputText.wire OutputText.xmlReserved values).toList.map Char.toNat)
    | "cdata" =>
      return renderFields ((OutputText.cdataWire values).toList.map Char.toNat)
    | "rows" =>
      let pieces := values.flatMap fun count =>
        OutputText.row (List.replicate count [])
      return renderFields (OutputText.syntaxTokens
        (OutputText.render OutputText.markdownReserved pieces))
    | _ => throw "Unknown text operation"
  | _ => throw "Expected operation|codepoints"

end PeriScribe.OutputTextOracle

def main : IO UInt32 :=
  runOracle PeriScribe.OutputTextOracle.respond
