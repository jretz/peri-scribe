import PeriScribe.ComponentIdentity
import PeriScribe.OracleProtocol

open PeriScribe.OracleProtocol

namespace PeriScribe.ComponentIdentityOracle

def natural : String → Except String Nat := readNatural "Invalid natural"

def optional : String → Except String (Option Nat) := readOptional "n" natural

def numbers (text : String) : Except String (List Nat) :=
  (spaceFields text).mapM natural

def encodedKey : ComponentIdentity.Key → String
  | .identifier value => s!"0 {value}"
  | .component value => s!"1 {value}"
  | .name value => s!"2 {value}"

def respond (line : String) : Except String String := do
  match line.splitOn "|" with
  | ["anchor", values] =>
    return toString (((ComponentIdentity.anchor (← numbers values)).map Int.ofNat)
      |>.getD (-1))
  | ["key", identifier, component, name] =>
    return encodedKey (ComponentIdentity.key (← optional identifier)
      (← optional component) (← natural name))
  | ["aliases", identifier, component, name] =>
    return String.intercalate " " ((ComponentIdentity.aliases (← optional identifier)
      (← optional component) (← natural name)).map encodedKey)
  | ["select", owner, values] =>
    let rows := (← numbers values).zipIdx |>.map fun (component, position) =>
      ComponentIdentity.Row.mk position (.component component) position
    return String.intercalate " " ((ComponentIdentity.history
      (.component (← natural owner)) rows).map (toString ∘ ComponentIdentity.Row.datum))
  | ["components", values] =>
    return String.intercalate " " ((ComponentIdentity.componentAliases
      (← numbers values)).map encodedKey)
  | ["storage", kind, values] =>
    let payload ← numbers values
    let value ← match kind with
      | "id" => pure (ComponentIdentity.StorageKey.identifier payload)
      | "name" => pure (.name payload)
      | "component" => pure (.component payload)
      | _ => throw "Unknown storage key kind"
    return String.intercalate " " ((ComponentIdentity.encode value).map toString)
  | _ => throw "Invalid component-identity operation"

end PeriScribe.ComponentIdentityOracle

def main : IO UInt32 :=
  runOracle PeriScribe.ComponentIdentityOracle.respond
