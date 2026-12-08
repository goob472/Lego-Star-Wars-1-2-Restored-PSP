// Decompiles every function into <outdir>/<entry>.c and writes <outdir>/index.tsv:
// entry, size, callers count, callees (entries), referenced strings, referenced global data addresses.
// Args: <outdir>
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.address.*;
import java.io.*;
import java.util.*;

public class DumpAll extends GhidraScript {
    @Override
    public void run() throws Exception {
        File dir = new File(getScriptArgs()[0]);
        dir.mkdirs();
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        Listing lst = currentProgram.getListing();
        ReferenceManager rm = currentProgram.getReferenceManager();
        PrintWriter idx = new PrintWriter(new FileWriter(new File(dir, "index.tsv")));
        idx.println("entry\tsize\tncallers\tcallees\tstrings\tglobals");
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            if (monitor.isCancelled()) break;
            Set<String> callees = new TreeSet<>();
            for (Function c : f.getCalledFunctions(monitor)) callees.add(c.getEntryPoint().toString());
            List<String> strs = new ArrayList<>();
            Set<String> globals = new TreeSet<>();
            for (Address a : f.getBody().getAddresses(true)) {
                for (Reference r : rm.getReferencesFrom(a)) {
                    if (!r.getReferenceType().isData()) continue;
                    Data d = lst.getDataAt(r.getToAddress());
                    if (d != null && d.getValue() instanceof String) {
                        strs.add(d.getValue().toString().replace("\t", " ").replace("\n", "\\n"));
                    } else {
                        globals.add(r.getToAddress().toString());
                    }
                }
            }
            int ncallers = f.getCallingFunctions(monitor).size();
            idx.println(f.getEntryPoint() + "\t" + f.getBody().getNumAddresses() + "\t" + ncallers + "\t"
                + String.join(",", callees) + "\t" + String.join(" | ", strs) + "\t" + String.join(",", globals));
            DecompileResults res = dec.decompileFunction(f, 60, monitor);
            try (PrintWriter o = new PrintWriter(new FileWriter(new File(dir, f.getEntryPoint() + ".c")))) {
                o.println(res.decompileCompleted() ? res.getDecompiledFunction().getC() : "(decompile failed)");
            }
        }
        idx.close();
    }
}
