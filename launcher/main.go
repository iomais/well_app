// مشغّل موقع «آبار مؤسسة أمة واحدة» على ويندوز.
// بيشتغل run_local.bat اللي جنبه في نفس المجلد، ويسيب نافذة الكونسول مفتوحة
// زي البات بالظبط، وبيقفل لما البات يقفل.
package main

import (
	"bufio"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
)

func pause() {
	fmt.Print("Press Enter to close...")
	bufio.NewReader(os.Stdin).ReadString('\n')
}

func main() {
	exe, err := os.Executable()
	dir := "."
	if err == nil {
		dir = filepath.Dir(exe)
	}
	bat := filepath.Join(dir, "run_local.bat")
	if _, statErr := os.Stat(bat); statErr != nil {
		fmt.Println("run_local.bat was not found next to this program.")
		fmt.Println("Keep this file inside the wells-local folder, next to run_local.bat.")
		pause()
		os.Exit(1)
	}

	cmd := exec.Command("cmd", "/c", "run_local.bat")
	cmd.Dir = dir
	cmd.Stdin = os.Stdin
	cmd.Stdout = os.Stdout
	cmd.Stderr = os.Stderr
	if runErr := cmd.Run(); runErr != nil {
		if ee, ok := runErr.(*exec.ExitError); ok {
			os.Exit(ee.ExitCode())
		}
		fmt.Println("Could not start the site:", runErr)
		pause()
		os.Exit(1)
	}
}
