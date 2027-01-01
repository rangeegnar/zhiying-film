using System;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Diagnostics;
using System.Windows.Forms;

[assembly: AssemblyTitle("DeepSeek Harness · Film 原生安装")]
internal static class NativeSetup {
    static readonly string Local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    const string Folder="Film-native-BUILD_ID";
    static string SelectParent() {
        using (var picker=new FolderBrowserDialog {
            Description="选择安装位置，将创建独立的 "+Folder+" 目录。首次联网安装需约 5 GB 可用空间。用户数据保存在本机应用数据目录，与 WSL 版分开。",
            SelectedPath=Local,ShowNewFolderButton=true})
            return picker.ShowDialog()==DialogResult.OK ? picker.SelectedPath : null;
    }

    static string Unpack(string parent) {
        parent=Path.GetFullPath(parent);
        if (!Directory.Exists(parent)||parent.Length>64||
            new DriveInfo(Path.GetPathRoot(parent)).DriveType!=DriveType.Fixed)
            throw new IOException("请选择较短的本机固定磁盘目录。");
        for(var d=new DirectoryInfo(parent);d!=null;d=d.Parent)
            if((d.Attributes&FileAttributes.ReparsePoint)!=0)
                throw new IOException("不支持链接或重定向目录。");
        var dest=Path.Combine(parent,Folder);
        if(Directory.Exists(dest)||File.Exists(dest))
            throw new IOException("此版本已存在。请双击已安装目录中的 start.cmd 重试，或另选安装位置。");
        var tmp=Path.Combine(parent,".film-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(tmp);
        using(var data=Assembly.GetExecutingAssembly().GetManifestResourceStream("film.zip"))
        using(var zip=new ZipArchive(data,ZipArchiveMode.Read)) {
            foreach(var entry in zip.Entries) {
                var path=Path.GetFullPath(Path.Combine(tmp,entry.FullName));
                if(!path.StartsWith(tmp+"\\",StringComparison.OrdinalIgnoreCase) || entry.FullName.Contains(":"))
                    throw new InvalidDataException("无效文件路径");
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                entry.ExtractToFile(path,false);
            }
        }
        Directory.Move(tmp,dest);
        return dest;
    }

    static ProcessStartInfo Shortcut(string target,string desktop) {
        string file=Path.Combine(desktop,"DeepSeek Harness (Film).lnk");
        if(File.Exists(file))file=Path.Combine(desktop,Folder+".lnk");
        if(File.Exists(file))throw new IOException("已有同名快捷方式。原有快捷方式未更改。");
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link=shell.CreateShortcut(file);
        var launch=new ProcessStartInfo(Path.Combine(target,"cache","clone","win32-x64","electron.exe"),
            "\""+Path.Combine(target,"app")+"\" --film-native"){UseShellExecute=true,WorkingDirectory=target};
        link.TargetPath=launch.FileName;
        link.Arguments=launch.Arguments;
        link.WorkingDirectory=target;
        link.Save();
        return launch;
    }

    [STAThread]
    static int Main(string[] args) {
        bool test=args.Length==1&&args[0]=="--test";
        try {
            Application.EnableVisualStyles();
            var parent=test?Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location):SelectParent();
            if(parent==null)return 2;
            var target=Unpack(parent);
            if(test)return File.Exists(Path.Combine(target,"start.cmd"))?0:1;
            var start=Path.Combine(target,"start.cmd");
            using(var task=Process.Start(new ProcessStartInfo(start,"--setup"){WorkingDirectory=target,UseShellExecute=true})) {
                task.WaitForExit();
                if(task.ExitCode!=0||!File.Exists(Path.Combine(target,"cache","native","win32-x64.json")))
                    throw new IOException("运行时准备失败。检查网络后重新运行 "+start);
            }
            var launch=Shortcut(target,Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory));
            if(MessageBox.Show("原生安装完成，是否启动 DeepSeek Harness？","Film",MessageBoxButtons.YesNo)==DialogResult.Yes)
                Process.Start(launch);
            return 0;
        } catch(Exception e) {
            if(test)File.WriteAllText(Path.Combine(Path.GetDirectoryName(Assembly.GetExecutingAssembly().Location),"test-error.txt"),e.Message);
            else MessageBox.Show(e.Message,"安装未完成",MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
