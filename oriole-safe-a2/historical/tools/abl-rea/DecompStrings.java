// Ghidra-Headless-Skript (K.3): findet Funktionen, die auf gegebene Strings
// verweisen, und dekompiliert sie (optional mit direkten Aufrufzielen).
// Aufruf: analyzeHeadless <proj> lyric -process liblyric_hwl.so -noanalysis
//   -scriptPath <dir> -postScript DecompStrings.java <ausgabe> <tiefe> <string>...
// "@0x1234abcd" dekompiliert die Funktion an dieser Adresse, "&0x1234abcd" alle
// Funktionen, die auf diese Adresse verweisen.
// Lokal für das Pixel 6.
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.mem.Memory;
import ghidra.program.model.symbol.Reference;

import java.io.File;
import java.io.PrintWriter;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.LinkedHashMap;
import java.util.Map;

public class DecompStrings extends GhidraScript {
	@Override
	public void run() throws Exception {
		String[] args = getScriptArgs();
		File out = new File(args[0]);
		out.mkdirs();
		int depth = Integer.parseInt(args[1]);
		DecompInterface di = new DecompInterface();
		di.openProgram(currentProgram);
		Memory mem = currentProgram.getMemory();
		Map<Function, Integer> todo = new LinkedHashMap<>();
		PrintWriter idx = new PrintWriter(new File(out, "index.txt"), "UTF-8");

		for (int i = 2; i < args.length; i++) {
			String s = args[i];
			if (s.startsWith("&")) {
				for (Reference r : getReferencesTo(toAddr(Long.parseUnsignedLong(s.substring(1).replaceFirst("^0x", ""), 16)))) {
					Function f = getFunctionContaining(r.getFromAddress());
					if (f != null) {
						todo.putIfAbsent(f, 0);
						idx.println(s + " <- " + f.getName() + " @" + f.getEntryPoint());
					}
				}
				continue;
			}
			if (s.startsWith("@")) {
				Address at = toAddr(Long.parseUnsignedLong(s.substring(1).replaceFirst("^0x", ""), 16));
				Function f = getFunctionAt(at);
				if (f == null)
					f = getFunctionContaining(at);
				if (f != null) {
					todo.putIfAbsent(f, 0);
					idx.println(s + " -> " + f.getName() + " @" + f.getEntryPoint());
				}
				continue;
			}
			byte[] pat = s.getBytes("UTF-8");
			Address a = mem.getMinAddress();
			while ((a = mem.findBytes(a, pat, null, true, monitor)) != null) {
				for (Reference r : getReferencesTo(a)) {
					Function f = getFunctionContaining(r.getFromAddress());
					if (f != null) {
						todo.putIfAbsent(f, 0);
						idx.println("\"" + s + "\" @" + a + " <- " + f.getName() + " @" + f.getEntryPoint());
					}
				}
				a = a.add(1);
			}
		}

		Deque<Function> queue = new ArrayDeque<>(todo.keySet());
		while (!queue.isEmpty()) {
			Function f = queue.poll();
			int d = todo.get(f);
			DecompileResults res = di.decompileFunction(f, 180, monitor);
			String code = res.decompileCompleted() ? res.getDecompiledFunction().getC() : "// Dekompilieren fehlgeschlagen: " + res.getErrorMessage();
			try (PrintWriter w = new PrintWriter(new File(out, f.getEntryPoint().toString() + ".c"), "UTF-8")) {
				w.println("// " + f.getName() + " @" + f.getEntryPoint() + " Tiefe " + d);
				w.println(code);
			}
			if (d < depth) {
				for (Function c : f.getCalledFunctions(monitor)) {
					if (!todo.containsKey(c) && !c.isThunk() && !c.isExternal()) {
						todo.put(c, d + 1);
						queue.add(c);
					}
				}
			}
		}
		idx.close();
		println("Dekompiliert: " + todo.size() + " Funktionen nach " + out);
	}
}
