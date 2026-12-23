// Dekomp.java <ausgabedatei> <hexadresse>... : enthaltende Funktionen dekompilieren
// (legt bei Bedarf eine Funktion an der Adresse an; Adresse ungerade = Thumb)
import ghidra.app.cmd.disassemble.ArmDisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.listing.Function;
import java.io.PrintWriter;
import java.io.FileOutputStream;

public class Dekomp extends GhidraScript {
    @Override public void run() throws Exception {
        String[] args = getScriptArgs();
        PrintWriter out = new PrintWriter(new FileOutputStream(args[0], true));
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        for (int i = 1; i < args.length; i++) {
            long v = Long.parseLong(args[i], 16);
            boolean thumb = (v & 1) != 0;
            Address z = toAddr(v & ~1L);
            Function f = getFunctionContaining(z);
            if (f == null) {
                // rückwärts den Thumb-Prolog suchen (push {..,lr}; add r7,sp / mov r7,sp)
                Address s0 = null;
                for (long o = 0; o < 0x3000; o += 2) {
                    Address c = z.subtract(o);
                    int b1 = getByte(c.add(1)) & 0xff, b2 = getByte(c.add(2)) & 0xff, b3 = getByte(c.add(3)) & 0xff;
                    if (b1 == 0xb5 && (b3 == 0xaf || (b2 == 0x6f && b3 == 0x46))) { s0 = c; break; }
                    Function g = getFunctionAt(c);
                    if (g != null && o > 0) break;
                }
                if (s0 != null) {
                    Function g = getFunctionContaining(s0);
                    if (g == null) {
                        clearListing(s0, z.add(3));
                        new ArmDisassembleCommand(s0, new AddressSet(s0), true).applyTo(currentProgram, monitor);
                        new CreateFunctionCmd(s0).applyTo(currentProgram, monitor);
                    }
                    f = getFunctionContaining(s0);
                }
            }
            if (f == null) { out.println("// ===== keine Funktion bei " + args[i]); continue; }
            DecompileResults r = dec.decompileFunction(f, 120, monitor);
            out.println("// ===== " + f.getName() + " @ " + f.getEntryPoint() + " (gesucht " + args[i] + ") Größe " + f.getBody().getNumAddresses());
            if (r != null && r.decompileCompleted()) out.println(r.getDecompiledFunction().getC());
            else out.println("// Dekompilieren fehlgeschlagen");
        }
        out.close();
    }
}
