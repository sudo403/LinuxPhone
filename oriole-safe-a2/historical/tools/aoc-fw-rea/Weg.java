// Weg.java <hexadresse>... : Funktion an der Adresse entfernen und Bereich leeren (Aufräumen falscher Einsprünge)
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
public class Weg extends GhidraScript {
    @Override public void run() throws Exception {
        for (String a : getScriptArgs()) {
            Address z = toAddr(Long.parseLong(a, 16));
            Function f = getFunctionAt(z);
            if (f != null) { Address e = f.getBody().getMaxAddress(); removeFunction(f); clearListing(z, e); println("entfernt " + a); }
        }
    }
}
