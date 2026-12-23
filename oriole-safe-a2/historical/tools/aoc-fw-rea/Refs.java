// Refs.java <hexadresse>... : Verweise auf Adressen samt enthaltender Funktion ausgeben
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;

public class Refs extends GhidraScript {
    @Override public void run() throws Exception {
        for (String a : getScriptArgs()) {
            Address z = toAddr(Long.parseLong(a, 16));
            ReferenceIterator it = currentProgram.getReferenceManager().getReferencesTo(z);
            int n = 0;
            while (it.hasNext()) {
                Reference r = it.next();
                Function f = getFunctionContaining(r.getFromAddress());
                println("REF " + a + " <- " + r.getFromAddress() + " " + r.getReferenceType() + " in " + (f == null ? "?" : f.getName() + "@" + f.getEntryPoint()));
                n++;
            }
            if (n == 0) println("REF " + a + " <- keine");
        }
    }
}
