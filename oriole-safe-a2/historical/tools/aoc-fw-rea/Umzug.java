// Umzug.java: DRAM-Block von der physischen Adresse 0x9800d000 auf die AoC-Sicht 0x7800d000 verschieben, nachanalysieren
import ghidra.app.script.GhidraScript;
import ghidra.program.model.mem.MemoryBlock;
public class Umzug extends GhidraScript {
    @Override public void run() throws Exception {
        MemoryBlock b = currentProgram.getMemory().getBlock(toAddr(0x9800d000L));
        if (b == null) { println("Block nicht gefunden"); return; }
        currentProgram.getMemory().moveBlock(b, toAddr(0x7800d000L), monitor);
        println("verschoben");
        analyzeAll(currentProgram);
        println("Funktionen: " + currentProgram.getFunctionManager().getFunctionCount());
    }
}
