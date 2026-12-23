// Ghidra-Headless-Skript (K.6): alle Verweise in einen Adressbereich, mit verweisender Funktion.
// Aufruf: -postScript RefsInRange.java <ausgabe> <start-hex> <ende-hex>
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceManager;
import ghidra.program.model.address.AddressIterator;
import java.io.File;
import java.io.PrintWriter;

public class RefsInRange extends GhidraScript {
	@Override
	public void run() throws Exception {
		String[] a = getScriptArgs();
		Address lo = toAddr(Long.parseUnsignedLong(a[1].replaceFirst("^0x", ""), 16));
		Address hi = toAddr(Long.parseUnsignedLong(a[2].replaceFirst("^0x", ""), 16));
		ReferenceManager rm = currentProgram.getReferenceManager();
		AddressIterator it = rm.getReferenceDestinationIterator(new AddressSet(lo, hi), true);
		try (PrintWriter w = new PrintWriter(new File(a[0]), "UTF-8")) {
			while (it.hasNext()) {
				Address to = it.next();
				for (Reference r : rm.getReferencesTo(to)) {
					Function f = getFunctionContaining(r.getFromAddress());
					w.println(to + " " + r.getFromAddress() + " " + (f == null ? "-" : f.getName() + "@" + f.getEntryPoint()));
				}
			}
		}
	}
}
