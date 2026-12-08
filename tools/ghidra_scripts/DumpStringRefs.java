// Finds strings matching a regex, lists references to them, and decompiles the referencing functions.
// Args: <regex> <outfile>
import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.*;
import ghidra.program.model.listing.*;
import ghidra.program.model.symbol.*;
import ghidra.program.model.address.*;
import java.io.*;
import java.util.*;
import java.util.regex.*;

public class DumpStringRefs extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        // commas separate alternatives (a '|' can't pass through the .bat launcher)
        // all args but the last are alternatives (cmd splits on commas)
        Pattern pat = Pattern.compile("(?i)" + String.join("|", Arrays.copyOf(args, args.length - 1)));
        PrintWriter out = new PrintWriter(new FileWriter(args[args.length - 1]));
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        Set<Function> funcs = new LinkedHashSet<>();
        ReferenceManager rm = currentProgram.getReferenceManager();
        FunctionManager fm = currentProgram.getFunctionManager();
        for (Data d : currentProgram.getListing().getDefinedData(true)) {
            if (!(d.getValue() instanceof String)) continue;
            Object v = d.getValue();
            if (v == null) continue;
            String s = v.toString();
            if (!pat.matcher(s).find()) continue;
            out.println("STRING " + d.getAddress() + " \"" + s + "\"");
            for (Reference r : rm.getReferencesTo(d.getAddress())) {
                Function f = fm.getFunctionContaining(r.getFromAddress());
                out.println("   ref from " + r.getFromAddress() + " in " + (f == null ? "?" : f.getName() + "@" + f.getEntryPoint()));
                if (f != null) funcs.add(f);
            }
        }
        out.println();
        for (Function f : funcs) {
            DecompileResults res = dec.decompileFunction(f, 60, monitor);
            out.println("==== " + f.getName() + " @ " + f.getEntryPoint() + " size " + f.getBody().getNumAddresses());
            out.println(res.decompileCompleted() ? res.getDecompiledFunction().getC() : "(decompile failed)");
        }
        out.close();
    }
}
