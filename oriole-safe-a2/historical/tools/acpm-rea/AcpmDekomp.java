// Nach der Analyse: Funktionszeiger im Abbild als Einsprungpunkte nachtragen
// (ungerade Wörter, die auf einen Thumb-Prolog „push {..., lr}“ zeigen), dann
// alle Funktionen dekompilieren und in eine Datei schreiben (Argument 1).
import ghidra.app.cmd.disassemble.ArmDisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.mem.Memory;
import java.io.PrintWriter;

public class AcpmDekomp extends GhidraScript {
    @Override public void run() throws Exception {
        Memory mem = currentProgram.getMemory();
        Address min = currentProgram.getMinAddress();
        long len = currentProgram.getMaxAddress().subtract(min) + 1;
        int neu = 0;
        for (long off = 0; off + 4 <= len; off += 4) {
            long w = mem.getInt(min.add(off)) & 0xffffffffL;
            if ((w & 1) == 0 || w >= len || w < 0x100) continue;
            Address z = min.add(w - 1);
            int b1 = mem.getByte(z.add(1)) & 0xff, b0 = mem.getByte(z) & 0xff;
            boolean prolog = b1 == 0xb5 || (b0 == 0x2d && b1 == 0xe9);
            if (!prolog) continue;
            if (getFunctionAt(z) != null) continue;
            if (getInstructionAt(z) == null) {
                ArmDisassembleCommand d = new ArmDisassembleCommand(z, new AddressSet(z), true);
                d.applyTo(currentProgram, monitor);
            }
            if (getInstructionAt(z) == null) continue;
            if (new CreateFunctionCmd(z).applyTo(currentProgram, monitor)) neu++;
        }
        println("Funktionen aus Zeigern nachgetragen: " + neu);
        analyzeChanges(currentProgram);

        String[] args = getScriptArgs();
        PrintWriter out = new PrintWriter(args[0], "UTF-8");
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        FunctionIterator it = currentProgram.getFunctionManager().getFunctions(true);
        int n = 0;
        while (it.hasNext() && !monitor.isCancelled()) {
            Function f = it.next();
            DecompileResults r = dec.decompileFunction(f, 60, monitor);
            out.println("// ===== " + f.getName() + " @ " + f.getEntryPoint() + " Größe " + f.getBody().getNumAddresses());
            if (r != null && r.decompileCompleted()) out.println(r.getDecompiledFunction().getC());
            else out.println("// Dekompilieren fehlgeschlagen");
            n++;
        }
        out.close();
        println("dekompiliert: " + n);
    }
}
