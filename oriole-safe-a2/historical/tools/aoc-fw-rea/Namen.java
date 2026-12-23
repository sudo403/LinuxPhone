// Namen.java <ausgabedatei> <teilname>... : Funktionen, deren (demanglierter) Name einen Teilnamen enthält, dekompilieren
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import java.io.PrintWriter;
public class Namen extends GhidraScript {
    @Override public void run() throws Exception {
        String[] a = getScriptArgs();
        PrintWriter out = new PrintWriter(a[0], "UTF-8");
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        FunctionIterator it = currentProgram.getFunctionManager().getFunctions(true);
        while (it.hasNext()) {
            Function f = it.next();
            String n = f.getName(true);
            boolean hit = false;
            for (int i = 1; i < a.length; i++) if (n.contains(a[i])) hit = true;
            if (!hit || f.isThunk()) continue;
            DecompileResults r = dec.decompileFunction(f, 120, monitor);
            out.println("// ===== " + n + " @ " + f.getEntryPoint());
            if (r != null && r.decompileCompleted()) out.println(r.getDecompiledFunction().getC());
        }
        out.close();
    }
}
