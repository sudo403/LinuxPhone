// Vor der Analyse: aggressiven ARM-Befehlssucher einschalten (Rohabbild ohne Einsprungpunkte)
import ghidra.app.script.GhidraScript;
public class AcpmVor extends GhidraScript {
    @Override public void run() throws Exception {
        setAnalysisOption(currentProgram, "ARM Aggressive Instruction Finder", "true");
    }
}
