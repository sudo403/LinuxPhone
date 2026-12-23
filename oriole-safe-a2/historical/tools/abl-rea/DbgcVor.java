// DBGC-Firmware (Cortex-M): Vektortabelle als Einsprungpunkte, aggressiver Befehlssucher.
import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.ArmDisassembleCommand;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
public class DbgcVor extends GhidraScript {
    @Override public void run() throws Exception {
        try { setAnalysisOption(currentProgram, "ARM Aggressive Instruction Finder", "true"); } catch (Exception e) { println("AIF: " + e); }
        for (int i = 1; i < 48; i++) {
            long w = currentProgram.getMemory().getInt(toAddr(i * 4)) & 0xffffffffL;
            if ((w & 1) == 0 || w > 0xc000) continue;
            Address z = toAddr(w - 1);
            new ArmDisassembleCommand(z, new AddressSet(z), true).applyTo(currentProgram, monitor);
            if (getFunctionAt(z) == null) createFunction(z, null);
        }
    }
}
