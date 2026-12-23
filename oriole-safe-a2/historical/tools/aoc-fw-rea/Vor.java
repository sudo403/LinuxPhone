// Vor.java: Thumb-Funktionsanfänge nachtragen (push {..,lr}; add r7,sp,#n / mov r7,sp), dann nachanalysieren
import ghidra.app.cmd.disassemble.ArmDisassembleCommand;
import ghidra.app.cmd.function.CreateFunctionCmd;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressSet;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.mem.MemoryBlock;

public class Vor extends GhidraScript {
    @Override public void run() throws Exception {
        Memory mem = currentProgram.getMemory();
        println("Funktionen vorher: " + currentProgram.getFunctionManager().getFunctionCount());
        int neu = 0;
        for (MemoryBlock b : mem.getBlocks()) {
            if (!b.isInitialized()) continue;
            byte[] d = new byte[(int) b.getSize()];
            b.getBytes(b.getStart(), d);
            for (int i = 0; i + 4 <= d.length; i += 2) {
                int b0 = d[i] & 0xff, b1 = d[i + 1] & 0xff, b2 = d[i + 2] & 0xff, b3 = d[i + 3] & 0xff;
                boolean p = (b1 == 0xb5 && (b3 == 0xaf || (b2 == 0x6f && b3 == 0x46)));
                if (!p) continue;
                Address z = b.getStart().add(i);
                if (getFunctionContaining(z) != null) continue;
                if (getInstructionContaining(z) != null && getInstructionAt(z) == null) continue;
                if (getInstructionAt(z) == null) {
                    clearListing(z, z.add(3));
                    new ArmDisassembleCommand(z, new AddressSet(z), true).applyTo(currentProgram, monitor);
                }
                if (getInstructionAt(z) == null) continue;
                if (new CreateFunctionCmd(z).applyTo(currentProgram, monitor)) neu++;
            }
        }
        println("nachgetragen: " + neu);
        analyzeChanges(currentProgram);
        println("Funktionen nachher: " + currentProgram.getFunctionManager().getFunctionCount());
    }
}
