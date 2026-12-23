import ghidra.app.script.GhidraScript;
public class AblVor extends GhidraScript {
    @Override public void run() throws Exception {
        try { setAnalysisOption(currentProgram, "Aggressive Instruction Finder", "true"); } catch (Exception e) { println("AIF: " + e); }
    }
}
