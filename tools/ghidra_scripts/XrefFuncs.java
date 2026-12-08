// Lists functions that reference each given address, with function size, and decompiles them.
// Args: <addr> [<addr> ...] <outfile>
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.address.*;
import java.io.*;
import java.util.*;

public class XrefFuncs extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        PrintWriter out = new PrintWriter(new FileWriter(args[args.length - 1]));
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        FunctionManager fm = currentProgram.getFunctionManager();
        Set<Function> all = new LinkedHashSet<>();
        for (int i = 0; i < args.length - 1; i++) {
            Address a = toAddr(args[i]);
            Set<Function> fs = new LinkedHashSet<>();
            for (Reference r : getReferencesTo(a)) {
                Function f = fm.getFunctionContaining(r.getFromAddress());
                if (f != null) fs.add(f);
            }
            out.println("ADDR " + a + " referenced by " + fs.size() + " functions");
            for (Function f : fs) out.println("   " + f.getName() + " size " + f.getBody().getNumAddresses());
            all.addAll(fs);
        }
        out.println();
        for (Function f : all) {
            DecompileResults res = dec.decompileFunction(f, 60, monitor);
            out.println("==== " + f.getName() + " @ " + f.getEntryPoint() + " size " + f.getBody().getNumAddresses());
            out.println(res.decompileCompleted() ? res.getDecompiledFunction().getC() : "(decompile failed)");
        }
        out.close();
    }
}
