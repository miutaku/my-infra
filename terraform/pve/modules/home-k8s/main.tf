locals {
  # Changing this replaces the protected ISOs. Upgrade running nodes with talosctl.
  talos_version = "v1.14.1"
  schematic_id  = "ce4c980550dd2ab1b17bbf2b08801c7eb59418eafe8f279833297925d67c7515"
  iso_url       = "https://factory.talos.dev/image/${local.schematic_id}/${local.talos_version}/metal-amd64.iso"
  iso_file_name = "home-k8s-${local.talos_version}-${substr(local.schematic_id, 0, 12)}-metal-amd64.iso"

  existing_nodes = {
    controlplane_01 = {
      name        = "controlplane-01-talos-home-pve-amd64", node_name = "pve-x570", vm_id = 13001
      mac_address = "02:54:00:13:00:01", ipv4_address = "192.168.11.137"
      cpu_cores   = 2, memory_mb = 4096
    }
    controlplane_02 = {
      name        = "controlplane-02-talos-home-pve-amd64", node_name = "pve-b550m", vm_id = 13002
      mac_address = "02:54:00:13:00:02", ipv4_address = "192.168.11.138"
      cpu_cores   = 2, memory_mb = 4096
    }
    controlplane_03 = {
      name        = "controlplane-03-talos-home-pve-amd64", node_name = "pve-b550m", vm_id = 13003
      mac_address = "02:54:00:13:00:03", ipv4_address = "192.168.11.139"
      cpu_cores   = 2, memory_mb = 4096
    }
    worker_01 = {
      name        = "worker-01-talos-home-pve-amd64", node_name = "pve-x570", vm_id = 13004
      mac_address = "02:54:00:13:00:04", ipv4_address = "192.168.11.140"
      cpu_cores   = 16, memory_mb = 20480, disk_gb = 96
      autostart   = false
    }
    worker_02 = {
      name        = "worker-02-talos-home-pve-amd64", node_name = "pve-b550m", vm_id = 13005
      mac_address = "02:54:00:13:00:05", ipv4_address = "192.168.11.141"
      cpu_cores   = 8, memory_mb = 20480, disk_gb = 96
    }
  }

  nodes = merge(local.existing_nodes, {
    worker_05 = {
      name         = "worker-05-talos-home-pve-amd64"
      node_name    = "pve-b550m"
      vm_id        = 13006
      mac_address  = "02:54:00:13:00:06"
      ipv4_address = "192.168.11.143"
      cpu_cores    = 6
      memory_mb    = 12288
      disk_gb      = 96
      data_disk    = { size = 8, serial = "reventer-ledger-05" }
    }
  })

  iso_hosts = toset([for node in values(local.nodes) : node.node_name])
}

resource "proxmox_download_file" "talos_iso" {
  provider = bpg
  for_each = local.iso_hosts

  content_type        = "iso"
  datastore_id        = "local"
  node_name           = each.value
  file_name           = local.iso_file_name
  url                 = local.iso_url
  overwrite           = false
  overwrite_unmanaged = false

  lifecycle {
    prevent_destroy = true
    # Import exposes the pinned volume ID, but no download settings.
    ignore_changes = [url]
  }
}

resource "proxmox_virtual_environment_vm" "talos" {
  provider = bpg
  for_each = local.nodes

  name        = each.value.name
  description = "Talos home-k8s production; owner=my-infra"
  tags        = ["home-k8s", "kubernetes", "production", "talos"]
  node_name   = each.value.node_name
  vm_id       = each.value.vm_id

  started                              = lookup(each.value, "autostart", true)
  on_boot                              = lookup(each.value, "autostart", true)
  protection                           = true
  stop_on_destroy                      = true
  reboot_after_update                  = false
  delete_unreferenced_disks_on_destroy = true

  bios          = "ovmf"
  machine       = "q35"
  boot_order    = ["scsi0", "ide2"]
  scsi_hardware = "virtio-scsi-single"

  agent {
    enabled = true
  }

  cpu {
    cores = each.value.cpu_cores
    type  = "host"
  }

  memory {
    dedicated = each.value.memory_mb
    floating  = 0
  }

  efi_disk {
    datastore_id = "local-zfs"
    file_format  = "raw"
    type         = "4m"
  }

  disk {
    datastore_id = "local-zfs"
    interface    = "scsi0"
    size         = lookup(each.value, "disk_gb", 24)
    discard      = "on"
    iothread     = true
    ssd          = true
  }

  dynamic "disk" {
    for_each = lookup(each.value, "data_disk", null) != null ? [each.value.data_disk] : []
    content {
      datastore_id = "local-zfs"
      interface    = "scsi1"
      size         = disk.value.size
      serial       = disk.value.serial
      discard      = "on"
      iothread     = true
      ssd          = true
    }
  }

  dynamic "hostpci" {
    for_each = lookup(each.value, "pci_mapping", null) != null ? [each.value.pci_mapping] : []
    content {
      device  = "hostpci0"
      mapping = hostpci.value
    }
  }

  cdrom {
    file_id   = proxmox_download_file.talos_iso[each.value.node_name].id
    interface = "ide2"
  }

  network_device {
    bridge      = "vmbr0"
    mac_address = each.value.mac_address
    model       = "virtio"
    vlan_id     = 11
  }

  operating_system { type = "l26" }
  serial_device { device = "socket" }
  vga { type = "serial0" }

  lifecycle {
    prevent_destroy = true
    # The importer checks ide3 and cannot read an existing ide2 ISO, and
    # stop_on_destroy is not stored by Proxmox. Do not add reboot_after_update:
    # imported VMs keep true, and the automatic apply would restart them.
    ignore_changes = [cdrom, stop_on_destroy]
  }
}
