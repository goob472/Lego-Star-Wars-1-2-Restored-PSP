// Writes the disassembly of every function to <outdir>/<entry>.asm (address, bytes, instruction).
// Args: <outdir>
import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.*;
import java.io.*;

public class DumpAsm extends GhidraScript {
    @Override
    public void run() throws Exception {
        File dir = new File(getScriptArgs()[0]);
        dir.mkdirs();
        Listing lst = currentProgram.getListing();
        for (Function f : currentProgram.getFunctionManager().getFunctions(true)) {
            if (monitor.isCancelled()) break;
            try (PrintWriter o = new PrintWriter(new FileWriter(new File(dir, f.getEntryPoint() + ".asm")))) {
                for (Instruction ins : lst.getInstructions(f.getBody(), true)) {
                    StringBuilder hex = new StringBuilder();
                    for (byte b : ins.getBytes()) hex.append(String.format("%02x", b));
                    o.println(ins.getAddress() + "  " + hex + "  " + ins);
                }
            }
        }
    }
}
