// Alle.java <ausgabedatei>: alle Funktionen dekompilieren
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import java.io.PrintWriter;
public class Alle extends GhidraScript {
    @Override public void run() throws Exception {
        PrintWriter out = new PrintWriter(getScriptArgs()[0], "UTF-8");
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        FunctionIterator it = currentProgram.getFunctionManager().getFunctions(true);
        while (it.hasNext() && !monitor.isCancelled()) {
            Function f = it.next();
            DecompileResults r = dec.decompileFunction(f, 30, monitor); out.flush();
            out.println("// ===== " + f.getName() + " @ " + f.getEntryPoint() + " Größe " + f.getBody().getNumAddresses());
            if (r != null && r.decompileCompleted()) out.println(r.getDecompiledFunction().getC());
            else out.println("// Dekompilieren fehlgeschlagen");
        }
        out.close();
    }
}
