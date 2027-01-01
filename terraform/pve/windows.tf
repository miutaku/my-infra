resource "proxmox_virtual_environment_vm" "work_windows" {
  provider  = bpg
  node_name = "pve-x570"
  vm_id     = 60000
  name      = "work-windows-home-amd64"
  tags      = ["windows", "work"]

  started = true
  on_boot = true

  bios          = "ovmf"
  machine       = "pc-q35-10.0+pve1"
  boot_order    = ["scsi0", "ide0", "net0"]
  scsi_hardware = "virtio-scsi-single"

  agent { enabled = true }

  cpu {
    cores = 12
    type  = "host"
  }

  memory { dedicated = 8196 }

  disk {
    datastore_id = "local-zfs"
    interface    = "scsi0"
    size         = 120
    cache        = "unsafe"
    iothread     = true
    ssd          = true
  }

  efi_disk {
    datastore_id      = "local-zfs"
    type              = "4m"
    pre_enrolled_keys = true
  }

  tpm_state {
    datastore_id = "local-zfs"
    version      = "v2.0"
  }

  audio_device {
    device = "ich9-intel-hda"
  }

  hostpci {
    device  = "hostpci0"
    mapping = proxmox_hardware_mapping_pci.gt710.name
    pcie    = true
    rombar  = true
    xvga    = true
  }

  hostpci {
    device  = "hostpci1"
    mapping = proxmox_hardware_mapping_pci.jmicron_scsi_controller.name
    rombar  = true
  }

  network_device {
    model       = "virtio"
    mac_address = "52:54:00:8c:83:18"
    bridge      = "vmbr0"
    vlan_id     = 11
  }

  usb {
    host = "0079:1803"
    usb3 = true
  }

  operating_system { type = "win11" }
  smbios { uuid = "e504b703-8e57-4715-a00d-537ca7785c9f" }
  vga { type = "virtio" }

  lifecycle {
    prevent_destroy = true
    # The provider cannot match these existing Proxmox values on import.
    ignore_changes = [machine, audio_device, smbios]
  }
}

import {
  to = proxmox_virtual_environment_vm.work_windows
  id = "pve-x570/60000"
}
