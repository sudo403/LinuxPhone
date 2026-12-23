import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.AddressSet;
public class Bl2Vor extends GhidraScript {
    @Override public void run() throws Exception {
        DisassembleCommand c = new DisassembleCommand(toAddr(0x1000), null, true);
        c.applyTo(currentProgram, monitor);
        createFunction(toAddr(0x1000), "bl2_start");
    }
}
